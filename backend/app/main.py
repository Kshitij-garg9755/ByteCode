import csv
import io
import json
import logging
import os
import re
from pathlib import Path
from uuid import uuid4
from datetime import date, datetime, timedelta
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Response, UploadFile, Request
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from PIL import Image, UnidentifiedImageError
from sqlalchemy import select, func, or_, case
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, aliased
from .database import get_db
from .models import College, User, Question, ProblemProgress, StudentQuestionNote, Bookmark, Assessment, AssessmentQuestion, AssessmentAttempt, ActivityEvent, CodingSubmission, CodingTestCase, ProctoringEvent, UserPreference, StudentStreak, Branch, Batch, Semester, CampusMessage
from .schemas import LoginIn, TokenOut, UserOut, StudentSignupIn, StudentQuestionNoteIn, QuestionIn, ProgressIn, AssessmentIn, CollegeSettingsIn, StudentCreateIn, StudentUpdateIn, AttemptSaveIn, ProctorEventIn, PreferenceIn, SubmissionIn, RunCodeIn, FacultyCreateIn, TestCasesIn, AssessmentQuestionsIn, NoteIn
from .security import create_token, read_token, verify_password, hash_password
from .judge.sandbox import run_case, runtime_status
from .seed import slugify
from .storage import StorageRequestError, delete_media, initialize_media_storage, read_media, store_media

logger = logging.getLogger(__name__)
app = FastAPI(title="ByteCode API", version="1.0.0", description="Campus placement preparation and analytics API")
JUDGE_ENABLED = os.getenv(
    "ENABLE_CODE_JUDGE",
    "false" if os.getenv("ENVIRONMENT", "development").lower() in {"production", "prod"} else "true",
).lower() in {"1", "true", "yes"}
origins = [o.strip() for o in os.getenv("FRONTEND_ORIGINS", os.getenv("FRONTEND_ORIGIN", "http://127.0.0.1:5173,http://localhost:5173")).split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

@app.on_event("startup")
def initialize_storage():
    initialize_media_storage()

@app.exception_handler(HTTPException)
async def http_error_response(request: Request, exc: HTTPException):
    from fastapi.responses import JSONResponse
    detail = exc.detail
    if isinstance(detail, dict) and "detail" in detail:
        payload = detail
    else:
        payload = {"detail": detail}
    return JSONResponse(status_code=exc.status_code, content=payload, headers=exc.headers)

@app.exception_handler(StorageRequestError)
async def storage_error_response(request: Request, exc: StorageRequestError):
    from fastapi.responses import JSONResponse
    logger.error("Media storage request failed: %s", exc, exc_info=(type(exc), exc, exc.__traceback__))
    return JSONResponse(status_code=503, content={"detail": "Media storage is unavailable"})

@app.exception_handler(Exception)
async def unexpected_error_response(request: Request, exc: Exception):
    from fastapi.responses import JSONResponse
    logger.exception("Unhandled API error for %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})
bearer = HTTPBearer(auto_error=False)
BRANCH_SHORT={"Computer Science & Engineering":"CSE","Information Technology":"IT","Electronics & Communication":"ECE","Mechanical Engineering":"ME"}

def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if not creds:
        raise HTTPException(401, "Sign-in required")
    try:
        claims = read_token(creds.credentials)
    except ValueError:
        raise HTTPException(401, "Session expired; sign in again")
    try:
        user_id = int(claims["sub"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(401, "Session expired; sign in again")
    user = db.get(User, user_id)
    if not user or not user.is_active or user.college_id != claims.get("college_id") or user.role != claims.get("role"):
        raise HTTPException(401, "Account is unavailable")
    return user

def require_admin(user: User = Depends(current_user)) -> User:
    if user.role not in ("admin", "faculty"):
        raise HTTPException(403, "Administrator or faculty access required")
    return user

def log_event(db: Session, user: User, event: str, entity_id: int | None = None):
    db.add(ActivityEvent(college_id=user.college_id, user_id=user.id, event_type=event, entity_id=entity_id))

def question_out(q: Question, include_solution=False):
    item = {"id":q.id,"title":q.title,"topic":q.topic,"difficulty":q.difficulty,"companies":json.loads(q.companies_json or "[]"),"statement":q.statement,"input_format":q.input_format,"output_format":q.output_format,"constraints":q.constraints,"examples":json.loads(q.examples_json or "[]"),"approach":q.approach,"hints":json.loads(q.hints_json or "[]"),"editorial":q.editorial,"time_complexity":q.time_complexity,"space_complexity":q.space_complexity,"is_published":q.is_published}
    if include_solution:
        item.update(solution_python=q.solution_python, solution_java=q.solution_java, solution_cpp=q.solution_cpp)
    return item

@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    try:
        from sqlalchemy import text
        db.execute(text("SELECT 1"))
        return {"status":"ok", "database":"connected", "students":db.scalar(select(func.count(User.id)).where(User.role=="student")) or 0, "questions":db.scalar(select(func.count(Question.id)).where(Question.is_published.is_(True))) or 0}
    except Exception as exc:
        logger.exception("Health check database query failed")
        raise HTTPException(503, "Database unavailable") from exc

@app.get("/api/judge/capabilities")
def judge_capabilities(user: User = Depends(current_user)):
    languages = runtime_status()
    if not JUDGE_ENABLED:
        languages["python"] = {"available": False, "diagnostic": "Code execution is disabled on this deployment."}
    return {"mode": "self-hosted" if JUDGE_ENABLED else "disabled", "languages": languages}

@app.get("/health")
def root_health(db: Session = Depends(get_db)):
    return health(db)

@app.post("/api/auth/login", response_model=TokenOut)
def login(data: LoginIn, db: Session = Depends(get_db)):
    email = data.email.lower()
    if data.college_id is not None:
        college = db.get(College, data.college_id)
        if not college or not college.is_active or not college.is_approved:
            raise HTTPException(404, "College is unavailable")
        users = list(db.scalars(select(User).where(User.college_id == college.id, User.email == email)).all())
    else:
        users = list(db.scalars(select(User).where(User.email == email)).all())
        if len(users) > 1:
            raise HTTPException(422, "This email belongs to multiple colleges. Select a college.")
    user = users[0] if users else None
    if not user or not user.is_active or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Email or password is incorrect")
    return {"access_token":create_token(user.id,user.college_id,user.role), "user":user}

@app.post("/api/auth/signup", response_model=TokenOut, status_code=201)
def signup(data: StudentSignupIn, db: Session = Depends(get_db)):
    college=db.scalar(select(College).where(College.id==data.college_id,College.is_active.is_(True),College.is_approved.is_(True)))
    if not college:
        raise HTTPException(404,"College is unavailable or awaiting approval")
    if db.scalar(select(User.id).where(User.college_id==college.id,User.email==data.email)):
        raise HTTPException(409,"That college email is already registered")
    if db.scalar(select(User.id).where(User.college_id==college.id,User.roll_number==data.roll_number)):
        raise HTTPException(409,"That roll number is already registered")
    member=User(college_id=college.id,email=data.email,password_hash=hash_password(data.password),
                full_name=data.name.strip(),roll_number=data.roll_number,role="student",is_active=True,
                branch=data.branch,semester=data.semester,batch=data.batch)
    db.add(member)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409,"That college email or roll number is already registered") from exc
    db.refresh(member)
    return {"access_token":create_token(member.id,member.college_id,member.role),"user":member}

@app.get("/api/auth/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user

AVATAR_DIR=Path(__file__).resolve().parents[1]/"uploads"/"avatars"
AVATAR_LIMIT=3*1024*1024
AVATAR_TYPES={
    "png":(b"\x89PNG\r\n\x1a\n","image/png"),
    "jpg":(b"\xff\xd8\xff","image/jpeg"),
    "webp":(b"RIFF","image/webp"),
}

@app.post("/api/profile/avatar")
async def upload_profile_avatar(file: UploadFile=File(...),user:User=Depends(current_user),db:Session=Depends(get_db)):
    content=await file.read(AVATAR_LIMIT+1)
    if len(content)>AVATAR_LIMIT:
        raise HTTPException(413,"Avatar must be 3 MB or smaller")
    detected=None
    for extension,(signature,_) in AVATAR_TYPES.items():
        if content.startswith(signature) and (extension!="webp" or (len(content)>=12 and content[8:12]==b"WEBP")):
            detected=extension;break
    if detected is None:
        raise HTTPException(415,"Upload a valid PNG, JPG, or WebP image")
    try:
        with Image.open(io.BytesIO(content)) as image:
            if image.format not in {"PNG","JPEG","WEBP"} or image.width*image.height>8_000_000:
                raise HTTPException(415,"Avatar image dimensions or format are not supported")
            image.verify()
        with Image.open(io.BytesIO(content)) as image:
            image.load()
    except (UnidentifiedImageError,OSError,SyntaxError,Image.DecompressionBombError,Image.DecompressionBombWarning,ValueError) as exc:
        raise HTTPException(415,"The uploaded file is not a valid supported image") from exc
    filename=f"{uuid4().hex}.{detected}"
    store_media(AVATAR_DIR,filename,content,AVATAR_TYPES[detected][1])
    old_filename=user.avatar_filename
    user.avatar_filename=filename
    try:
        db.commit()
    except Exception:
        db.rollback()
        delete_media(AVATAR_DIR,filename)
        raise HTTPException(500,"Avatar could not be saved")
    if old_filename and old_filename!=filename:
        delete_media(AVATAR_DIR,old_filename)
    return {"avatar_filename":filename,"avatar_url":f"/api/media/avatars/{filename}"}

@app.delete("/api/profile/avatar",status_code=204)
def delete_profile_avatar(user:User=Depends(current_user),db:Session=Depends(get_db)):
    old_filename=user.avatar_filename
    user.avatar_filename=None
    db.commit()
    if old_filename:
        delete_media(AVATAR_DIR,old_filename)
    return Response(status_code=204)

@app.get("/api/media/avatars/{filename}",include_in_schema=False)
def serve_profile_avatar(filename:str,db:Session=Depends(get_db)):
    if not re.fullmatch(r"[0-9a-f]{32}\.(png|jpg|webp)",filename):
        raise HTTPException(404,"Avatar not found")
    if not db.scalar(select(User.id).where(User.avatar_filename==filename)):
        raise HTTPException(404,"Avatar not found")
    content=read_media(AVATAR_DIR,filename)
    if content is None:
        raise HTTPException(404,"Avatar file not found")
    return Response(content,media_type=AVATAR_TYPES[filename.rsplit(".",1)[1]][1],headers={"X-Content-Type-Options":"nosniff"})

CHAT_IMAGE_DIR=Path(__file__).resolve().parents[1]/"uploads"/"chat"
CHAT_IMAGE_LIMIT=5*1024*1024
CHAT_IMAGE_TYPES={
    "png":(b"\x89PNG\r\n\x1a\n","image/png","PNG"),
    "jpg":(b"\xff\xd8\xff","image/jpeg","JPEG"),
    "webp":(b"RIFF","image/webp","WEBP"),
}

def chat_message_out(message:CampusMessage,sender:User,viewer:User):
    return {
        "id":message.id,
        "student_id":message.student_id,
        "sender_id":sender.id,
        "sender_name":sender.full_name,
        "sender_role":sender.role,
        "body":"Message removed by campus admin" if message.deleted_for_everyone else message.body,
        "image_url":f"/api/chat/messages/{message.id}/image" if message.image_filename and not message.deleted_for_everyone else None,
        "created_at":message.created_at,
        "is_deleted":message.deleted_for_everyone,
        "can_delete":viewer.role in ("admin","faculty") or (viewer.role=="student" and sender.id==viewer.id),
    }

def chat_target_student(user:User,student_id:int|None,db:Session):
    if user.role=="student":
        if student_id is not None and student_id!=user.id:
            raise HTTPException(403,"Students can only message their own campus inbox")
        return user.id
    if user.role not in ("admin","faculty"):
        raise HTTPException(403,"Student or campus administrator access required")
    if student_id is None:
        raise HTTPException(422,"Select a student conversation")
    student=db.get(User,student_id)
    if not student or student.college_id!=user.college_id or student.role!="student":
        raise HTTPException(404,"Student conversation not found")
    return student.id

def validate_chat_image(content:bytes):
    detected=None
    for extension,(signature,_,image_format) in CHAT_IMAGE_TYPES.items():
        if content.startswith(signature) and (extension!="webp" or (len(content)>=12 and content[8:12]==b"WEBP")):
            detected=(extension,image_format)
            break
    if detected is None:
        raise HTTPException(415,"Upload a valid PNG, JPG, or WebP image")
    try:
        with Image.open(io.BytesIO(content)) as image:
            if image.format!=detected[1] or image.width*image.height>16_000_000:
                raise HTTPException(415,"Image dimensions or format are not supported")
            image.verify()
        with Image.open(io.BytesIO(content)) as image:
            image.load()
    except (UnidentifiedImageError,OSError,SyntaxError,Image.DecompressionBombError,Image.DecompressionBombWarning,ValueError) as exc:
        raise HTTPException(415,"The uploaded file is not a valid supported image") from exc
    return detected[0]

@app.get("/api/chat/threads")
def list_chat_threads(user:User=Depends(require_admin),db:Session=Depends(get_db)):
    latest_messages=select(
        CampusMessage.student_id.label("student_id"),
        func.max(CampusMessage.id).label("message_id"),
    ).where(CampusMessage.college_id==user.college_id).group_by(CampusMessage.student_id).subquery()
    student=aliased(User)
    sender=aliased(User)
    rows=db.execute(
        select(student,CampusMessage,sender)
        .join(latest_messages,latest_messages.c.student_id==student.id)
        .join(CampusMessage,CampusMessage.id==latest_messages.c.message_id)
        .join(sender,sender.id==CampusMessage.sender_id)
        .where(student.college_id==user.college_id,student.role=="student")
        .order_by(CampusMessage.id.desc())
    ).all()
    return [{
        "student_id":student_row.id,
        "student_name":student_row.full_name,
        "roll_number":student_row.roll_number,
        "branch":student_row.branch,
        "last_message":chat_message_out(message,sender_row,user),
    } for student_row,message,sender_row in rows]

@app.get("/api/chat/messages")
def list_chat_messages(
    student_id:int|None=None,
    before_id:int|None=Query(default=None,ge=1),
    limit:int=Query(default=100,ge=1,le=200),
    user:User=Depends(current_user),
    db:Session=Depends(get_db),
):
    target_id=chat_target_student(user,student_id,db)
    query=select(CampusMessage,User).join(User,User.id==CampusMessage.sender_id).where(
        CampusMessage.college_id==user.college_id,
        CampusMessage.student_id==target_id,
    )
    if user.role=="student":
        query=query.where(CampusMessage.hidden_for_student.is_(False))
    if before_id is not None:
        query=query.where(CampusMessage.id<before_id)
    rows=db.execute(query.order_by(CampusMessage.id.desc()).limit(limit)).all()
    return [chat_message_out(message,sender,user) for message,sender in reversed(rows)]

@app.post("/api/chat/messages",status_code=201)
async def send_chat_message(
    body:str=Form(default="",max_length=4000),
    student_id:int|None=Form(default=None),
    file:UploadFile|None=File(default=None),
    user:User=Depends(current_user),
    db:Session=Depends(get_db),
):
    target_id=chat_target_student(user,student_id,db)
    content=None
    extension=None
    if file is not None:
        content=await file.read(CHAT_IMAGE_LIMIT+1)
        if len(content)>CHAT_IMAGE_LIMIT:
            raise HTTPException(413,"Images must be 5 MB or smaller")
        extension=validate_chat_image(content)
    clean_body=body.strip()
    if not clean_body and content is None:
        raise HTTPException(422,"Write a message or attach an image")
    filename=None
    if content is not None and extension is not None:
        filename=f"{uuid4().hex}.{extension}"
        store_media(CHAT_IMAGE_DIR,filename,content,CHAT_IMAGE_TYPES[extension][1])
    message=CampusMessage(
        college_id=user.college_id,
        student_id=target_id,
        sender_id=user.id,
        body=clean_body,
        image_filename=filename,
    )
    db.add(message)
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        if filename is not None:
            delete_media(CHAT_IMAGE_DIR,filename)
        logger.exception("Could not save campus chat message")
        raise HTTPException(500,"Message could not be saved") from exc
    db.refresh(message)
    return chat_message_out(message,user,user)

@app.delete("/api/chat/messages/{message_id}")
def delete_chat_message(message_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    message=db.get(CampusMessage,message_id)
    if not message or message.college_id!=user.college_id:
        raise HTTPException(404,"Message not found")
    if user.role=="student":
        if message.student_id!=user.id or message.sender_id!=user.id:
            raise HTTPException(403,"Students can only delete their own messages")
        message.hidden_for_student=True
        db.commit()
        return {"deleted":True,"for_everyone":False}
    if user.role not in ("admin","faculty"):
        raise HTTPException(403,"Student or campus administrator access required")
    old_filename=message.image_filename
    message.body=""
    message.image_filename=None
    message.deleted_for_everyone=True
    db.commit()
    if old_filename and re.fullmatch(r"[0-9a-f]{32}\.(png|jpg|webp)",old_filename):
        delete_media(CHAT_IMAGE_DIR,old_filename)
    return {"deleted":True,"for_everyone":True}

@app.get("/api/chat/messages/{message_id}/image",include_in_schema=False)
def get_chat_image(message_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    message=db.get(CampusMessage,message_id)
    if not message or message.college_id!=user.college_id:
        raise HTTPException(404,"Image not found")
    if user.role=="student" and (message.student_id!=user.id or message.hidden_for_student):
        raise HTTPException(404,"Image not found")
    if message.deleted_for_everyone or not message.image_filename or not re.fullmatch(r"[0-9a-f]{32}\.(png|jpg|webp)",message.image_filename):
        raise HTTPException(404,"Image not found")
    content=read_media(CHAT_IMAGE_DIR,message.image_filename)
    if content is None:
        raise HTTPException(404,"Image not found")
    extension=message.image_filename.rsplit(".",1)[1]
    return Response(content,media_type=CHAT_IMAGE_TYPES[extension][1],headers={"X-Content-Type-Options":"nosniff","Cache-Control":"private, no-store"})

@app.put("/api/auth/me", response_model=UserOut)
def update_me(data:StudentUpdateIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    values=data.model_dump(exclude_unset=True)
    for key in ("full_name","email"):
        if values.get(key):setattr(user,key,values[key])
    try:db.commit()
    except Exception:
        db.rollback();raise HTTPException(409,"Email address is already used in this college")
    db.refresh(user);return user

@app.get("/api/public/colleges")
def public_colleges(search: str = "", db: Session = Depends(get_db)):
    query = select(College).where(College.is_active.is_(True), College.is_approved.is_(True))
    if search:
        query = query.where(or_(College.name.ilike(f"%{search}%"), College.location.ilike(f"%{search}%"), College.state.ilike(f"%{search}%")))
    colleges = list(db.scalars(query.order_by(College.name).limit(200)).all())
    return [{"id": c.id, "name": c.name, "slug": c.slug, "location": c.location, "state": c.state,
             "tagline": c.tagline, "logo_url": c.logo_url, "primary_color": c.primary_color,
             "secondary_color": c.secondary_color, "academic_session": c.academic_session} for c in colleges]

@app.get("/api/public/colleges/{college_id}/options")
def public_college_options(college_id: int, db: Session = Depends(get_db)):
    college = db.get(College, college_id)
    if not college or not college.is_active or not college.is_approved:
        raise HTTPException(404, "College is unavailable")
    branches = list(db.scalars(select(Branch).where(Branch.college_id == college_id).order_by(Branch.name)).all())
    batches = list(db.scalars(select(Batch).where(Batch.college_id == college_id).order_by(Batch.name)).all())
    semesters = list(db.scalars(select(Semester).where(Semester.college_id == college_id).order_by(Semester.number)).all())
    return {"branches": [{"id": b.id, "name": b.name, "code": b.code} for b in branches],
            "batches": [{"id": b.id, "name": b.name} for b in batches],
            "semesters": [{"id": s.id, "number": s.number, "name": s.name} for s in semesters],
            "academic_session": college.academic_session}

@app.get("/api/college")
def college_info(user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = db.get(College,user.college_id)
    return {"id":c.id,"name":c.name,"slug":c.slug,"tagline":c.tagline,"website":c.website,"logo_url":c.logo_url,"primary_color":c.primary_color,"secondary_color":c.secondary_color,"academic_session":c.academic_session}

@app.put("/api/college")
def update_college(data: CollegeSettingsIn, user: User=Depends(require_admin), db: Session=Depends(get_db)):
    c=db.get(College,user.college_id)
    for key,value in data.model_dump().items(): setattr(c,key,value)
    db.commit(); db.refresh(c)
    return college_info(user,db)

@app.get("/api/content-version")
def content_version(user:User=Depends(current_user),db:Session=Depends(get_db)):
    question_filters=[or_(Question.college_id.is_(None),Question.college_id==user.college_id)]
    assessment_filters=[Assessment.college_id==user.college_id]
    if user.role=="student":
        question_filters.append(Question.is_published.is_(True))
        assessment_filters.append(Assessment.is_published.is_(True))
    question_state=db.execute(select(func.count(Question.id),func.max(Question.id),func.max(Question.updated_at)).where(*question_filters)).one()
    assessment_state=db.execute(select(func.count(Assessment.id),func.max(Assessment.id),func.max(Assessment.updated_at)).where(*assessment_filters)).one()
    return {
        "questions":{"count":question_state[0],"latest_id":question_state[1],"updated_at":question_state[2]},
        "assessments":{"count":assessment_state[0],"latest_id":assessment_state[1],"updated_at":assessment_state[2]},
    }

@app.get("/api/questions")
def list_questions(search: str="", topic: str="", difficulty: str="", company: str="", published_only: bool=True, page:int=Query(1,ge=1), limit:int=Query(50,ge=1,le=150), user:User=Depends(current_user), db:Session=Depends(get_db)):
    q=select(Question).where(or_(Question.college_id.is_(None),Question.college_id==user.college_id))
    if published_only and user.role=="student": q=q.where(Question.is_published.is_(True))
    if search: q=q.where(Question.title.ilike(f"%{search}%"))
    if topic: q=q.where(Question.topic==topic)
    if difficulty: q=q.where(Question.difficulty==difficulty)
    if company:
        q=q.where(Question.companies_json.ilike(f"%{json.dumps(company)[1:-1]}%"))
    total=db.scalar(select(func.count()).select_from(q.subquery())) or 0
    items=list(db.scalars(q.order_by(Question.id).offset((page-1)*limit).limit(limit)).all())
    return {"items":[question_out(x) for x in items],"page":page,"limit":limit,"total":total}

@app.post("/api/questions", status_code=201)
def create_question(data:QuestionIn,user:User=Depends(require_admin),db:Session=Depends(get_db)):
    values=data.model_dump()
    q=Question(college_id=user.college_id,slug=f"{slugify(data.title)}-{datetime.utcnow().timestamp():.0f}",title=data.title,topic=data.topic,difficulty=data.difficulty,statement=data.statement,input_format=data.input_format,output_format=data.output_format,constraints=data.constraints,examples_json=json.dumps(data.examples),companies_json=json.dumps(data.companies),solution_python=data.solution_python,solution_java=data.solution_java,solution_cpp=data.solution_cpp,approach=data.approach,hints_json=json.dumps(data.hints),editorial=data.editorial,time_complexity=data.time_complexity,space_complexity=data.space_complexity,is_published=data.is_published)
    db.add(q);db.commit();db.refresh(q);return question_out(q,True)

@app.get("/api/questions/{question_id}")
def get_question(question_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    q=db.get(Question,question_id)
    if not q or (q.college_id not in (None,user.college_id)) or (not q.is_published and user.role=="student"): raise HTTPException(404,"Question not found")
    return question_out(q,user.role in ("admin","faculty"))

@app.put("/api/questions/{question_id}")
def update_question(question_id:int,data:QuestionIn,user:User=Depends(require_admin),db:Session=Depends(get_db)):
    q=db.get(Question,question_id)
    if not q or q.college_id!=user.college_id: raise HTTPException(404,"Campus question not found")
    for key,value in data.model_dump().items():
        column={"examples":"examples_json","companies":"companies_json","hints":"hints_json"}.get(key,key)
        setattr(q,column,json.dumps(value) if key in ("examples","companies","hints") else value)
    db.commit();db.refresh(q);return question_out(q,True)

@app.delete("/api/questions/{question_id}",status_code=204)
def delete_question(question_id:int,user:User=Depends(require_admin),db:Session=Depends(get_db)):
    q=db.get(Question,question_id)
    if not q or q.college_id!=user.college_id: raise HTTPException(404,"Campus question not found")
    db.delete(q);db.commit();return Response(status_code=204)

@app.get("/api/progress")
def get_progress(user:User=Depends(current_user),db:Session=Depends(get_db)):
    rows=db.execute(select(ProblemProgress,Question).join(Question).where(ProblemProgress.user_id==user.id)).all()
    saved=set(db.scalars(select(Bookmark.question_id).where(Bookmark.user_id==user.id)).all())
    return [{**question_out(q),"status":p.status,"note":p.note,"code_python":p.code_python,"code_java":p.code_java,"code_cpp":p.code_cpp,"bookmarked":q.id in saved,"solved_at":p.solved_at} for p,q in rows]

@app.put("/api/progress/{question_id}")
def save_progress(question_id:int,data:ProgressIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    q=db.get(Question,question_id)
    if not q or (q.college_id not in (None,user.college_id)): raise HTTPException(404,"Question not found")
    p=db.scalar(select(ProblemProgress).where(ProblemProgress.user_id==user.id,ProblemProgress.question_id==question_id))
    if not p: p=ProblemProgress(user_id=user.id,question_id=question_id);db.add(p)
    was_solved=p.status=="solved"
    if data.status not in ("pending","solved","revision"): raise HTTPException(422,"Unsupported question status")
    if data.status=="solved" and not db.scalar(select(CodingSubmission.id).where(CodingSubmission.user_id==user.id,CodingSubmission.question_id==question_id,CodingSubmission.status=="AC").limit(1)):
        raise HTTPException(409,"Run all judge tests successfully before marking this problem solved.")
    for field,value in data.model_dump().items(): setattr(p,field,value)
    if data.status=="solved" and p.solved_at is None: p.solved_at=datetime.utcnow()
    if data.status!="solved": p.solved_at=None
    if data.status=="solved" and not was_solved:
        streak=db.scalar(select(StudentStreak).where(StudentStreak.college_id==user.college_id,StudentStreak.user_id==user.id,StudentStreak.activity_date==date.today()))
        if streak is None:db.add(StudentStreak(college_id=user.college_id,user_id=user.id,activity_date=date.today(),activity_count=1))
        else:streak.activity_count+=1
    log_event(db,user,"question_solved" if data.status=="solved" else "question_progress_saved",question_id)
    db.commit();db.refresh(p);return {"id":p.id,"question_id":p.question_id,"status":p.status,"note":p.note,"solved_at":p.solved_at}

@app.get("/api/notes")
def list_notes(user:User=Depends(current_user),db:Session=Depends(get_db)):
    catalog_scope=or_(Question.college_id.is_(None),Question.college_id==user.college_id)
    progress={qid:status for qid,status in db.execute(select(ProblemProgress.question_id,ProblemProgress.status).where(ProblemProgress.user_id==user.id)).all()}
    legacy=db.execute(select(ProblemProgress.question_id,ProblemProgress.note,Question.title,Question.topic,Question.difficulty).join(Question,Question.id==ProblemProgress.question_id).where(ProblemProgress.user_id==user.id,ProblemProgress.note!="",catalog_scope)).all()
    structured=db.execute(select(StudentQuestionNote,Question).join(Question,Question.id==StudentQuestionNote.question_id).where(StudentQuestionNote.user_id==user.id,catalog_scope)).all()
    notes={qid:{"question_id":qid,"title":title,"topic":topic,"difficulty":difficulty,"status":progress.get(qid,"revisit"),"note":note,"fields":{"key_intuition":"","approach":note,"complexity":"","edge_cases":"","reminders":"","saved_code":""}} for qid,note,title,topic,difficulty in legacy}
    for record,question in structured:
        fields={"key_intuition":record.key_intuition,"approach":record.approach,"complexity":record.complexity,"edge_cases":record.edge_cases,"reminders":record.reminders,"saved_code":record.saved_code}
        text="\n".join(f"{label}: {value}" for label,value in (("Key intuition",record.key_intuition),("Approach",record.approach),("Complexity",record.complexity),("Edge cases",record.edge_cases),("Revision reminders",record.reminders),("Saved code",record.saved_code)) if value.strip())
        legacy_note=notes.get(question.id,{}).get("note")
        notes[question.id]={"question_id":question.id,"title":question.title,"topic":question.topic,"difficulty":question.difficulty,"status":progress.get(question.id,"revisit"),"note":legacy_note or text,"fields":fields}
    return list(notes.values())

@app.get("/api/questions/{question_id}/notes")
def get_question_notes(question_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    question=db.get(Question,question_id)
    if not question or question.college_id not in (None,user.college_id):
        raise HTTPException(404,"Question not found")
    record=db.scalar(select(StudentQuestionNote).where(StudentQuestionNote.user_id==user.id,StudentQuestionNote.question_id==question_id))
    legacy=db.scalar(select(ProblemProgress.note).where(ProblemProgress.user_id==user.id,ProblemProgress.question_id==question_id))
    if record:
        return {"question_id":question_id,"key_intuition":record.key_intuition,"approach":record.approach,"edge_cases":record.edge_cases,"complexity":record.complexity,"reminders":record.reminders,"saved_code":record.saved_code}
    return {"question_id":question_id,"key_intuition":"","approach":legacy or "","edge_cases":"","complexity":"","reminders":"","saved_code":""}

@app.delete("/api/questions/{question_id}/notes",status_code=204)
def delete_question_notes(question_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    question=db.get(Question,question_id)
    if not question or question.college_id not in (None,user.college_id):
        raise HTTPException(404,"Question not found")
    db.query(StudentQuestionNote).filter(StudentQuestionNote.user_id==user.id,StudentQuestionNote.question_id==question_id).delete(synchronize_session=False)
    progress=db.scalar(select(ProblemProgress).where(ProblemProgress.user_id==user.id,ProblemProgress.question_id==question_id))
    if progress:
        progress.note=""
    db.commit()
    return Response(status_code=204)

@app.put("/api/questions/{question_id}/notes")
def save_question_notes(question_id:int,data:StudentQuestionNoteIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    question=db.get(Question,question_id)
    if not question or question.college_id not in (None,user.college_id):
        raise HTTPException(404,"Question not found")
    record=db.scalar(select(StudentQuestionNote).where(StudentQuestionNote.user_id==user.id,StudentQuestionNote.question_id==question_id))
    if record is None:
        record=StudentQuestionNote(user_id=user.id,question_id=question_id,**data.model_dump())
        db.add(record)
    else:
        for field,value in data.model_dump().items():
            setattr(record,field,value)
    db.commit()
    return {"question_id":question_id,**data.model_dump(),"updated_at":record.updated_at}

@app.put("/api/notes/{question_id}")
def save_note(question_id:int,data:NoteIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    question=db.get(Question,question_id)
    if not question or question.college_id not in (None,user.college_id):raise HTTPException(404,"Question not found")
    progress=db.scalar(select(ProblemProgress).where(ProblemProgress.user_id==user.id,ProblemProgress.question_id==question_id))
    if not progress:progress=ProblemProgress(user_id=user.id,question_id=question_id,status="pending");db.add(progress)
    progress.note=data.note;db.commit();return {"question_id":question_id,"note":progress.note}

@app.post("/api/bookmarks/{question_id}",status_code=201)
def add_bookmark(question_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    question=db.get(Question,question_id)
    if not question or question.college_id not in (None,user.college_id): raise HTTPException(404,"Question not found")
    row=db.scalar(select(Bookmark).where(Bookmark.user_id==user.id,Bookmark.question_id==question_id))
    if not row: db.add(Bookmark(user_id=user.id,question_id=question_id));db.commit()
    return {"question_id":question_id,"bookmarked":True}

@app.delete("/api/bookmarks/{question_id}",status_code=204)
def remove_bookmark(question_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    row=db.scalar(select(Bookmark).where(Bookmark.user_id==user.id,Bookmark.question_id==question_id))
    if row: db.delete(row);db.commit()
    return Response(status_code=204)

@app.get("/api/dashboard/student")
def student_dashboard(user:User=Depends(current_user),db:Session=Depends(get_db)):
    catalog_filter=(Question.is_published.is_(True),or_(Question.college_id.is_(None),Question.college_id==user.college_id))
    total=db.scalar(select(func.count(Question.id)).where(*catalog_filter)) or 0
    progress_rows=db.execute(select(ProblemProgress.status,func.count(ProblemProgress.id)).join(Question,Question.id==ProblemProgress.question_id).where(ProblemProgress.user_id==user.id,*catalog_filter).group_by(ProblemProgress.status)).all()
    progress_counts={status:count for status,count in progress_rows}
    solved=progress_counts.get("solved",0)
    in_revision=progress_counts.get("revision",0)
    pending=max(0,total-solved-in_revision)
    recent=db.execute(select(ActivityEvent,Question).join(Question,ActivityEvent.entity_id==Question.id).where(ActivityEvent.user_id==user.id).order_by(ActivityEvent.created_at.desc()).limit(10)).all()
    topic_rows=db.execute(select(Question.topic,func.count(Question.id),func.sum(case((ProblemProgress.status=="solved",1),else_=0))).outerjoin(ProblemProgress,(ProblemProgress.question_id==Question.id)&(ProblemProgress.user_id==user.id)).where(*catalog_filter).group_by(Question.topic).order_by(Question.topic)).all()
    topics=[{"topic":topic,"total":count,"solved":int(done or 0),"mastery":round(int(done or 0)/max(count,1)*100)} for topic,count,done in topic_rows]
    readiness=round(sum(item["mastery"] for item in topics)/max(len(topics),1))
    accuracy_rows=db.execute(select(Question.topic,func.count(CodingSubmission.id),func.sum(case((CodingSubmission.status=="AC",1),else_=0))).join(CodingSubmission,CodingSubmission.question_id==Question.id).where(CodingSubmission.user_id==user.id).group_by(Question.topic)).all()
    accuracy=[{"topic":topic,"submissions":count,"accepted":int(ok or 0),"accuracy":round(int(ok or 0)/max(count,1)*100)} for topic,count,ok in accuracy_rows]
    weak_topics=[item["topic"] for item in sorted(topics,key=lambda x:x["mastery"])[:3]]
    activity_dates=set(db.scalars(select(StudentStreak.activity_date).where(StudentStreak.college_id==user.college_id,StudentStreak.user_id==user.id)).all())
    cursor=date.today() if date.today() in activity_dates else date.today()-timedelta(days=1) if date.today()-timedelta(days=1) in activity_dates else None
    streak=0
    while cursor and cursor in activity_dates:streak+=1;cursor-=timedelta(days=1)
    attempted_qids=set(db.scalars(select(CodingSubmission.question_id).where(CodingSubmission.college_id==user.college_id,CodingSubmission.user_id==user.id)).all())
    attempted_qids.update(db.scalars(select(ProblemProgress.question_id).where(ProblemProgress.user_id==user.id,ProblemProgress.status!="pending")).all())
    attempted=len(attempted_qids)
    submission_count=db.scalar(select(func.count(CodingSubmission.id)).where(CodingSubmission.college_id==user.college_id,CodingSubmission.user_id==user.id)) or 0
    accepted_count=db.scalar(select(func.count(CodingSubmission.id)).where(CodingSubmission.college_id==user.college_id,CodingSubmission.user_id==user.id,CodingSubmission.status=="AC")) or 0
    personal_accuracy=round(100*accepted_count/max(submission_count,1))
    weekly=[]
    for offset in range(6,-1,-1):
        day=date.today()-timedelta(days=offset)
        count=db.scalar(select(func.sum(StudentStreak.activity_count)).where(StudentStreak.college_id==user.college_id,StudentStreak.user_id==user.id,StudentStreak.activity_date==day)) or 0
        weekly.append({"date":day.isoformat(),"day":day.strftime("%a"),"solved":int(count)})
    difficulty_rows=db.execute(select(Question.difficulty,func.count(Question.id),func.sum(case((ProblemProgress.status=="solved",1),else_=0))).outerjoin(ProblemProgress,(ProblemProgress.question_id==Question.id)&(ProblemProgress.user_id==user.id)).where(*catalog_filter).group_by(Question.difficulty).order_by(Question.difficulty)).all()
    difficulty_progress=[{"difficulty":level,"total":int(count),"solved":int(done or 0)} for level,count,done in difficulty_rows]
    bookmarks=db.scalar(select(func.count(Bookmark.id)).where(Bookmark.user_id==user.id)) or 0
    college=db.get(College,user.college_id)
    return {"student":{"id":user.id,"name":user.full_name,"roll_number":user.roll_number,"branch":user.branch,"semester":user.semester,"college_name":college.name if college else None},"stats":{"total_problems":total,"solved":solved,"attempted":attempted,"in_revision":in_revision,"pending":max(0,total-attempted),"readiness_score":readiness,"personal_accuracy":personal_accuracy,"current_streak":streak,"bookmarks":bookmarks},"topic_mastery":topics,"submission_accuracy":accuracy,"difficulty_progress":difficulty_progress,"weekly_activity":weekly,"weak_topics":weak_topics,"recent_activity":[{"event":e.event_type,"question_id":q.id,"title":q.title,"created_at":e.created_at} for e,q in recent]}

@app.get("/api/learning-path")
def learning_path(user:User=Depends(current_user),db:Session=Depends(get_db)):
    topic_rows=db.execute(
        select(Question.topic,func.count(Question.id),func.sum(case((ProblemProgress.status=="solved",1),else_=0)))
        .outerjoin(ProblemProgress,(ProblemProgress.question_id==Question.id)&(ProblemProgress.user_id==user.id))
        .where(Question.is_published.is_(True),or_(Question.college_id.is_(None),Question.college_id==user.college_id))
        .group_by(Question.topic)
    ).all()
    accuracy_rows=db.execute(
        select(Question.topic,func.count(CodingSubmission.id),func.sum(case((CodingSubmission.status=="AC",1),else_=0)))
        .join(CodingSubmission,CodingSubmission.question_id==Question.id)
        .where(CodingSubmission.user_id==user.id)
        .group_by(Question.topic)
    ).all()
    accuracy={topic:{"attempts":int(count),"accepted":int(accepted or 0),"accuracy":round(100*int(accepted or 0)/max(int(count),1))} for topic,count,accepted in accuracy_rows}
    notes={topic:count for topic,count in db.execute(
        select(Question.topic,func.count(StudentQuestionNote.id))
        .join(StudentQuestionNote,StudentQuestionNote.question_id==Question.id)
        .where(StudentQuestionNote.user_id==user.id)
        .group_by(Question.topic)
    ).all()}
    preferred=["Arrays","Strings","Binary Search","Recursion","Linked Lists","Stacks","Queues","Trees","Graphs","Greedy Algorithms","Sorting","Searching","Dynamic Programming"]
    indexed={topic:{"topic":topic,"total":int(total),"solved":int(solved or 0),"mastery":round(100*int(solved or 0)/max(int(total),1)),"submissions":accuracy.get(topic,{"attempts":0})["attempts"],"accuracy":accuracy.get(topic,{"accuracy":0})["accuracy"],"saved_notes":notes.get(topic,0)} for topic,total,solved in topic_rows}
    ordered=[indexed.pop(topic) for topic in preferred if topic in indexed]
    ordered.extend(sorted(indexed.values(),key=lambda item:item["topic"]))
    weak=sorted(ordered,key=lambda item:(item["mastery"],item["accuracy"] if item["submissions"] else 100,item["topic"]))[:3]
    focus=weak[0]["topic"] if weak else None
    candidate=None
    if focus:
        candidate=db.execute(
            select(Question,ProblemProgress.status)
            .outerjoin(ProblemProgress,(ProblemProgress.question_id==Question.id)&(ProblemProgress.user_id==user.id))
            .where(Question.topic==focus,Question.is_published.is_(True),or_(Question.college_id.is_(None),Question.college_id==user.college_id),or_(ProblemProgress.id.is_(None),ProblemProgress.status!="solved"))
            .order_by(Question.difficulty,Question.id)
        ).first()
    if candidate is None:
        candidate=db.execute(
            select(Question,ProblemProgress.status)
            .outerjoin(ProblemProgress,(ProblemProgress.question_id==Question.id)&(ProblemProgress.user_id==user.id))
            .where(Question.is_published.is_(True),or_(Question.college_id.is_(None),Question.college_id==user.college_id),or_(ProblemProgress.id.is_(None),ProblemProgress.status!="solved"))
            .order_by(Question.id)
        ).first()
    recommended=None
    if candidate:
        q,status=candidate
        recommended={**question_out(q),"status":status or "pending","reason":f"Build confidence in {q.topic}; your recent solved history shows this is a focus area."}
    return {"roadmap":ordered,"weak_topics":[item["topic"] for item in weak],"recommended_next":recommended}

@app.get("/api/revisions")
def list_revisions(user:User=Depends(current_user),db:Session=Depends(get_db)):
    rows=db.execute(select(ProblemProgress,Question).join(Question,Question.id==ProblemProgress.question_id).where(ProblemProgress.user_id==user.id,ProblemProgress.status=="revision",or_(Question.college_id.is_(None),Question.college_id==user.college_id)).order_by(ProblemProgress.updated_at.asc())).all()
    return [{**question_out(question),"note":progress.note,"updated_at":progress.updated_at} for progress,question in rows]

@app.post("/api/submissions",status_code=201)
def create_submission(data:SubmissionIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    if not JUDGE_ENABLED:
        raise HTTPException(503,"Code execution is disabled on this deployment.")
    question=db.get(Question,data.question_id)
    if not question or question.college_id not in (None,user.college_id) or (not question.is_published and user.role=="student"):
        raise HTTPException(404,"Question not found")
    submission=CodingSubmission(college_id=user.college_id,user_id=user.id,question_id=question.id,language=data.language,source_code=data.source_code,status="queued")
    db.add(submission);db.commit();db.refresh(submission)
    return {"id":submission.id,"status":submission.status,"message":"Submission queued for the self-hosted local judge worker."}

@app.post("/api/questions/{question_id}/run")
def run_question_sample(question_id:int,data:RunCodeIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    if not JUDGE_ENABLED:
        raise HTTPException(503,"Code execution is disabled on this deployment.")
    question=db.get(Question,question_id)
    if not question or question.college_id not in (None,user.college_id) or (not question.is_published and user.role=="student"):
        raise HTTPException(404,"Question not found")
    capability=runtime_status().get(data.language)
    if not capability or not capability["available"]:
        raise HTTPException(400,str(capability["diagnostic"]) if capability else f"Unsupported language: {data.language}")
    sample=db.scalar(select(CodingTestCase).where(CodingTestCase.question_id==question.id,CodingTestCase.is_hidden.is_(False)).order_by(CodingTestCase.id).limit(1))
    if sample:
        input_data=sample.input_data
        expected_output=sample.expected_output
        timeout_ms=sample.time_limit_ms
    else:
        examples=json.loads(question.examples_json or "[]")
        if not examples or not examples[0].get("input"):
            raise HTTPException(422,"No runnable sample input is configured for this problem.")
        input_data=examples[0]["input"]
        expected_output=examples[0].get("output","")
        timeout_ms=2000
    result=run_case(data.language,data.source_code,input_data,expected_output,timeout_ms)
    return {"status":result.status,"output":result.stdout,"expected_output":expected_output,"message":result.output,"runtime_ms":result.runtime_ms}

@app.get("/api/submissions")
def list_submissions(user:User=Depends(current_user),db:Session=Depends(get_db),limit:int=Query(50,ge=1,le=100)):
    rows=db.scalars(select(CodingSubmission).where(CodingSubmission.college_id==user.college_id,CodingSubmission.user_id==user.id).order_by(CodingSubmission.created_at.desc()).limit(limit)).all()
    return [{"id":row.id,"question_id":row.question_id,"language":row.language,"status":row.status,"score":row.score,"result_detail":row.result_detail,"runtime_ms":row.runtime_ms,"memory_kb":row.memory_kb,"test_results":json.loads(row.results_json or "[]"),"created_at":row.created_at} for row in rows]

@app.put("/api/admin/questions/{question_id}/test-cases")
def replace_test_cases(question_id:int,data:TestCasesIn,user:User=Depends(require_admin),db:Session=Depends(get_db)):
    question=db.get(Question,question_id)
    if not question or question.college_id not in (None,user.college_id):raise HTTPException(404,"Question not found")
    db.query(CodingTestCase).filter(CodingTestCase.question_id==question_id).delete(synchronize_session=False)
    db.add_all([CodingTestCase(question_id=question_id,**case.model_dump()) for case in data.cases])
    question.updated_at=datetime.utcnow()
    db.commit();return {"question_id":question_id,"test_cases":len(data.cases)}

@app.get("/api/leaderboard")
def leaderboard(batch:str="",branch:str="",limit:int=Query(50,ge=1,le=200),user:User=Depends(current_user),db:Session=Depends(get_db)):
    q=select(User.id,User.full_name,User.branch,User.batch,func.count(ProblemProgress.id).label("solved")).outerjoin(ProblemProgress,(ProblemProgress.user_id==User.id)&(ProblemProgress.status=="solved")).where(User.college_id==user.college_id,User.role=="student",User.is_active.is_(True))
    if batch:q=q.where(User.batch==batch)
    if branch:q=q.where(User.branch==BRANCH_SHORT.get(branch,branch))
    rows=db.execute(q.group_by(User.id).order_by(func.count(ProblemProgress.id).desc(),User.full_name.asc()).limit(limit)).all()
    return [{"rank":i+1,"user_id":r.id,"name":r.full_name,"branch":BRANCH_SHORT.get(r.branch,r.branch),"batch":r.batch,"solved":r.solved} for i,r in enumerate(rows)]

@app.get("/api/preferences")
def get_preferences(user:User=Depends(current_user),db:Session=Depends(get_db)):
    pref=db.scalar(select(UserPreference).where(UserPreference.user_id==user.id))
    return {"theme":pref.theme if pref else "system"}

@app.put("/api/preferences")
def save_preferences(data:PreferenceIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    pref=db.scalar(select(UserPreference).where(UserPreference.user_id==user.id))
    if not pref:pref=UserPreference(user_id=user.id);db.add(pref)
    pref.theme=data.theme;db.commit();return {"theme":pref.theme}

@app.get("/api/admin/students")
def list_students(search:str="",branch:str="",semester:str="",batch:str="",page:int=Query(1,ge=1),limit:int=Query(50,ge=1,le=200),user:User=Depends(require_admin),db:Session=Depends(get_db)):
    q=select(User).where(User.college_id==user.college_id,User.role=="student")
    if search:q=q.where(or_(User.full_name.ilike(f"%{search}%"),User.email.ilike(f"%{search}%"),User.roll_number.ilike(f"%{search}%")))
    if branch:q=q.where(User.branch=={"CSE":"Computer Science & Engineering","IT":"Information Technology","ECE":"Electronics & Communication","ME":"Mechanical Engineering"}.get(branch,branch))
    if semester:q=q.where(User.semester==semester)
    if batch:q=q.where(User.batch==batch)
    total=db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows=list(db.scalars(q.order_by(User.full_name).offset((page-1)*limit).limit(limit)).all())
    output=[]
    for s in rows:
        solved=db.scalar(select(func.count(ProblemProgress.id)).where(ProblemProgress.user_id==s.id,ProblemProgress.status=="solved")) or 0
        output.append({"id":s.id,"name":s.full_name,"roll_number":s.roll_number,"email":s.email,"branch":BRANCH_SHORT.get(s.branch,s.branch),"semester":s.semester,"batch":s.batch,"solved":solved,"status":"Active" if s.is_active else "Inactive"})
    return {"items":output,"total":total,"page":page,"limit":limit}

@app.post("/api/admin/students",status_code=201)
def create_student(data:StudentCreateIn,user:User=Depends(require_admin),db:Session=Depends(get_db)):
    from .security import hash_password
    student=User(college_id=user.college_id,full_name=data.name,email=data.email,roll_number=data.roll_number,branch=data.branch,semester=data.semester,batch=data.batch,password_hash=hash_password(data.password),role="student")
    db.add(student)
    try:db.commit()
    except Exception:db.rollback();raise HTTPException(409,"A student with that email or roll number already exists")
    db.refresh(student);return UserOut.model_validate(student)

@app.patch("/api/admin/students/{student_id}")
def update_student(student_id:int,data:StudentUpdateIn,user:User=Depends(require_admin),db:Session=Depends(get_db)):
    student=db.get(User,student_id)
    if not student or student.college_id!=user.college_id or student.role!="student":raise HTTPException(404,"Student not found")
    for key,value in data.model_dump(exclude_unset=True).items():
        if value is not None:setattr(student,key,value)
    try: db.commit()
    except Exception:
        db.rollback();raise HTTPException(409,"A student with that email or roll number already exists")
    db.refresh(student);return UserOut.model_validate(student)

@app.delete("/api/admin/students/{student_id}",status_code=204)
def delete_student(student_id:int,user:User=Depends(require_admin),db:Session=Depends(get_db)):
    student=db.get(User,student_id)
    if not student or student.college_id!=user.college_id or student.role!="student":raise HTTPException(404,"Student not found")
    db.delete(student);db.commit();return Response(status_code=204)

@app.get("/api/admin/export/students.csv")
def export_students(user:User=Depends(require_admin),db:Session=Depends(get_db)):
    output=io.StringIO();writer=csv.writer(output);writer.writerow(["Name","Email","Roll number","Branch","Semester","Batch","Active"])
    for s in db.scalars(select(User).where(User.college_id==user.college_id,User.role=="student").order_by(User.full_name)):
        writer.writerow([s.full_name,s.email,s.roll_number,s.branch,s.semester,s.batch,s.is_active])
    return Response(output.getvalue(),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=campusprep-students.csv"})

@app.get("/api/admin/export/analytics.csv")
def export_analytics_csv(user:User=Depends(require_admin),db:Session=Depends(get_db)):
    report=analytics(user,db)
    output=io.StringIO();writer=csv.writer(output)
    writer.writerow(["scope","name","students","problems_solved","saved_notes","submissions","accepted_submissions","average_solved_per_student"])
    writer.writerow(["college","All campus",report["total_students"],report["problems_solved"],report["saved_notes"],report["coding_submissions"],report["accepted_submissions"],""])
    for row in report["branch_performance"]:
        writer.writerow(["branch",row["branch"],row["students"],row["problems_solved"],row["saved_notes"],row["submissions"],row["accepted_submissions"],row["avg_solved_per_student"]])
    for row in report["batch_performance"]:
        writer.writerow(["batch",row["batch"],row["students"],row["problems_solved"],row["saved_notes"],row["submissions"],row["accepted_submissions"],""])
    return Response(output.getvalue(),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=campusprep-learning-analytics.csv"})

@app.get("/api/admin/export/analytics.json")
def export_analytics_json(user:User=Depends(require_admin),db:Session=Depends(get_db)):
    payload=analytics(user,db)
    return Response(json.dumps(payload,default=str,indent=2),media_type="application/json",headers={"Content-Disposition":"attachment; filename=campusprep-analytics.json"})

@app.post("/api/admin/import/students.csv")
async def import_students(file:UploadFile=File(...), user:User=Depends(require_admin),db:Session=Depends(get_db)):
    raw=await file.read()
    if len(raw)>5_000_000: raise HTTPException(413,"CSV file must be 5 MB or smaller")
    try: content=raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc: raise HTTPException(422,"CSV file must use UTF-8 encoding") from exc
    reader=csv.DictReader(io.StringIO(content));created=0
    from .security import hash_password
    for row in reader:
        email=(row.get("email") or row.get("Email") or "").strip().lower();name=(row.get("name") or row.get("Name") or "").strip();roll=(row.get("roll_number") or row.get("Roll Number") or "").strip()
        if not (email and name and roll):continue
        if db.scalar(select(User.id).where(User.college_id==user.college_id,or_(User.email==email,User.roll_number==roll))):continue
        db.add(User(college_id=user.college_id,email=email,full_name=name,roll_number=roll,branch=row.get("branch") or row.get("Branch") or "CSE",semester=row.get("semester") or row.get("Semester") or "VII",batch=row.get("batch") or row.get("Batch") or "2023-27",password_hash=hash_password(os.getenv("STUDENT_IMPORT_INITIAL_PASSWORD", "Welcome@123")),role="student"));created+=1
    try: db.commit()
    except Exception:
        db.rollback();raise HTTPException(409,"CSV import could not be committed; no records were imported")
    return {"created":created,"message":"Imported accounts use the configured initial password; distribute it through a secure channel."}

@app.get("/api/admin/analytics")
def analytics(user:User=Depends(require_admin),db:Session=Depends(get_db)):
    students=list(db.scalars(select(User).where(User.college_id==user.college_id,User.role=="student")).all())
    total=len(students);active=sum(1 for s in students if s.is_active)
    solved_total=db.scalar(select(func.count(ProblemProgress.id)).join(User).where(User.college_id==user.college_id,ProblemProgress.status=="solved")) or 0
    by_branch=[]
    by_batch=[]
    for branch,count in db.execute(select(User.branch,func.count(User.id)).where(User.college_id==user.college_id,User.role=="student").group_by(User.branch)):
        member_ids=list(db.scalars(select(User.id).where(User.college_id==user.college_id,User.role=="student",User.branch==branch)).all())
        solved_for_branch=db.scalar(select(func.count(ProblemProgress.id)).where(ProblemProgress.user_id.in_(member_ids),ProblemProgress.status=="solved")) if member_ids else 0
        note_count=db.scalar(select(func.count(StudentQuestionNote.id)).where(StudentQuestionNote.user_id.in_(member_ids))) if member_ids else 0
        submission_count=db.scalar(select(func.count(CodingSubmission.id)).where(CodingSubmission.user_id.in_(member_ids))) if member_ids else 0
        accepted_count=db.scalar(select(func.count(CodingSubmission.id)).where(CodingSubmission.user_id.in_(member_ids),CodingSubmission.status=="AC")) if member_ids else 0
        by_branch.append({"branch":BRANCH_SHORT.get(branch,branch),"students":count,"problems_solved":solved_for_branch or 0,"avg_solved_per_student":round((solved_for_branch or 0)/max(count,1),1),"saved_notes":note_count or 0,"submissions":submission_count or 0,"accepted_submissions":accepted_count or 0})
    for batch,count in db.execute(select(User.batch,func.count(User.id)).where(User.college_id==user.college_id,User.role=="student").group_by(User.batch)):
        member_ids=list(db.scalars(select(User.id).where(User.college_id==user.college_id,User.role=="student",User.batch==batch)).all())
        solved_count=db.scalar(select(func.count(ProblemProgress.id)).where(ProblemProgress.user_id.in_(member_ids),ProblemProgress.status=="solved")) if member_ids else 0
        note_count=db.scalar(select(func.count(StudentQuestionNote.id)).where(StudentQuestionNote.user_id.in_(member_ids))) if member_ids else 0
        sub_count=db.scalar(select(func.count(CodingSubmission.id)).where(CodingSubmission.user_id.in_(member_ids))) if member_ids else 0
        accept_count=db.scalar(select(func.count(CodingSubmission.id)).where(CodingSubmission.user_id.in_(member_ids),CodingSubmission.status=="AC")) if member_ids else 0
        by_batch.append({"batch":batch or "Unassigned","students":count,"problems_solved":solved_count or 0,"saved_notes":note_count or 0,"submissions":sub_count or 0,"accepted_submissions":accept_count or 0})
    average_score=db.scalar(select(func.avg(AssessmentAttempt.score)).join(Assessment,Assessment.id==AssessmentAttempt.assessment_id).join(User,User.id==AssessmentAttempt.user_id).where(User.college_id==user.college_id,AssessmentAttempt.score.is_not(None)))
    submission_total=db.scalar(select(func.count(CodingSubmission.id)).where(CodingSubmission.college_id==user.college_id)) or 0
    accepted_total=db.scalar(select(func.count(CodingSubmission.id)).where(CodingSubmission.college_id==user.college_id,CodingSubmission.status=="AC")) or 0
    note_total=db.scalar(select(func.count(StudentQuestionNote.id)).join(User,User.id==StudentQuestionNote.user_id).where(User.college_id==user.college_id)) or 0
    attempt_total=db.scalar(select(func.count(AssessmentAttempt.id)).join(User,User.id==AssessmentAttempt.user_id).where(User.college_id==user.college_id)) or 0
    submitted_total=db.scalar(select(func.count(AssessmentAttempt.id)).join(User,User.id==AssessmentAttempt.user_id).where(User.college_id==user.college_id,AssessmentAttempt.status=="submitted")) or 0
    proctor_events=db.scalar(select(func.count(ProctoringEvent.id)).join(User,User.id==ProctoringEvent.user_id).where(User.college_id==user.college_id)) or 0
    activity_30d=db.scalar(select(func.count(ActivityEvent.id)).where(ActivityEvent.college_id==user.college_id,ActivityEvent.created_at>=datetime.utcnow()-timedelta(days=30))) or 0
    return {"total_students":total,"active_students":active,"problems_solved":solved_total,"saved_notes":note_total,"coding_submissions":submission_total,"accepted_submissions":accepted_total,"submission_acceptance_rate":round(100*accepted_total/max(submission_total,1),1),"assessment_attempts":attempt_total,"submitted_assessments":submitted_total,"proctoring_events":proctor_events,"practice_events_30d":activity_30d,"average_mock_score":round(float(average_score),1) if average_score is not None else None,"branch_performance":by_branch,"batch_performance":by_batch}

@app.get("/api/assessments")
def list_assessments(user:User=Depends(current_user),db:Session=Depends(get_db)):
    return [{"id":a.id,"title":a.title,"kind":a.kind,"description":a.description,"duration_minutes":a.duration_minutes,"total_marks":a.total_marks,"starts_at":a.starts_at,"ends_at":a.ends_at,"is_published":a.is_published,"question_count":db.scalar(select(func.count(AssessmentQuestion.id)).where(AssessmentQuestion.assessment_id==a.id)) or 0} for a in db.scalars(select(Assessment).where(Assessment.college_id==user.college_id).order_by(Assessment.id))]

@app.post("/api/assessments",status_code=201)
def create_assessment(data:AssessmentIn,user:User=Depends(require_admin),db:Session=Depends(get_db)):
    a=Assessment(college_id=user.college_id,**data.model_dump());db.add(a)
    try: db.commit()
    except Exception:
        db.rollback();raise HTTPException(409,"Assessment could not be saved")
    db.refresh(a);return {"id":a.id,"title":a.title,"kind":a.kind,"duration_minutes":a.duration_minutes}

@app.put("/api/assessments/{assessment_id}/questions")
def assign_assessment_questions(assessment_id:int,data:AssessmentQuestionsIn,user:User=Depends(require_admin),db:Session=Depends(get_db)):
    assessment=db.get(Assessment,assessment_id)
    if not assessment or assessment.college_id!=user.college_id:raise HTTPException(404,"Assessment not found")
    if len(set(data.question_ids))!=len(data.question_ids):raise HTTPException(422,"Question IDs must be unique")
    questions=list(db.scalars(select(Question).where(Question.id.in_(data.question_ids),or_(Question.college_id.is_(None),Question.college_id==user.college_id))).all())
    if len(questions)!=len(data.question_ids):raise HTTPException(422,"One or more questions are unavailable to this campus")
    db.query(AssessmentQuestion).filter(AssessmentQuestion.assessment_id==assessment.id).delete(synchronize_session=False)
    db.add_all([AssessmentQuestion(college_id=user.college_id,assessment_id=assessment.id,question_id=qid,points=1,position=i) for i,qid in enumerate(data.question_ids)])
    assessment.updated_at=datetime.utcnow()
    db.commit();return {"assessment_id":assessment.id,"question_count":len(data.question_ids)}

@app.post("/api/assessments/{assessment_id}/attempts",status_code=201)
def start_attempt(assessment_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    a=db.get(Assessment,assessment_id)
    if not a or a.college_id!=user.college_id or not a.is_published:raise HTTPException(404,"Assessment not found")
    attempt=db.scalar(select(AssessmentAttempt).where(AssessmentAttempt.assessment_id==a.id,AssessmentAttempt.user_id==user.id))
    if not attempt:
        now=datetime.utcnow()
        attempt=AssessmentAttempt(assessment_id=a.id,user_id=user.id,started_at=now,expires_at=now+timedelta(minutes=a.duration_minutes))
        db.add(attempt);db.commit();db.refresh(attempt)
    elif attempt.status=="in_progress" and not attempt.expires_at:
        started=attempt.started_at or datetime.utcnow()
        attempt.expires_at=started+timedelta(minutes=a.duration_minutes)
        db.commit();db.refresh(attempt)
    if attempt.status=="in_progress" and attempt.expires_at and datetime.utcnow()>=attempt.expires_at:
        attempt.status="submitted";attempt.submitted_at=datetime.utcnow();db.commit();db.refresh(attempt)
    expires_at=attempt.expires_at.isoformat()+"Z" if attempt.expires_at else None
    return {"id":attempt.id,"status":attempt.status,"answers":json.loads(attempt.answers_json),"expires_at":expires_at,"tab_switch_count":attempt.tab_switch_count,"questions":[question_out(q) for q in db.scalars(select(Question).join(AssessmentQuestion).where(AssessmentQuestion.assessment_id==a.id, AssessmentQuestion.college_id==user.college_id).order_by(AssessmentQuestion.position))]}

@app.put("/api/assessments/{assessment_id}/attempts")
def save_attempt(assessment_id:int,data:AttemptSaveIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    a=db.get(Assessment,assessment_id);attempt=db.scalar(select(AssessmentAttempt).where(AssessmentAttempt.assessment_id==assessment_id,AssessmentAttempt.user_id==user.id))
    if not a or a.college_id!=user.college_id or not attempt:raise HTTPException(404,"Start this assessment first")
    if attempt.status=="submitted":raise HTTPException(409,"This attempt has already been submitted")
    if attempt.expires_at and datetime.utcnow()>=attempt.expires_at:
        attempt.status="submitted";attempt.submitted_at=datetime.utcnow();db.commit();raise HTTPException(409,"Assessment time expired; attempt was auto-submitted")
    attempt.answers_json=json.dumps(data.answers)
    if data.submit:
        question_rows=db.execute(select(AssessmentQuestion.question_id, AssessmentQuestion.points, Question.topic).join(Question, Question.id==AssessmentQuestion.question_id).where(AssessmentQuestion.assessment_id==a.id, AssessmentQuestion.college_id==user.college_id)).all()
        if set(data.answers)-{str(row.question_id) for row in question_rows}:
            raise HTTPException(422,"Answers contain a question outside this assessment")
        attempt.status="submitted";attempt.submitted_at=datetime.utcnow()
        # The legacy assessment format has no answer key. Do not report a fake zero.
        attempt.score=None
    db.commit();return {"status":attempt.status,"score":attempt.score}

@app.post("/api/assessments/{assessment_id}/proctor-events",status_code=201)
def record_proctor_event(assessment_id:int,data:ProctorEventIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    attempt=db.scalar(select(AssessmentAttempt).where(AssessmentAttempt.assessment_id==assessment_id,AssessmentAttempt.user_id==user.id))
    if not attempt or attempt.status!="in_progress":raise HTTPException(409,"No active assessment attempt")
    event=ProctoringEvent(assessment_id=assessment_id,user_id=user.id,event_type=data.event_type,details_json=json.dumps(data.details))
    if data.event_type=="tab_hidden":attempt.tab_switch_count+=1;attempt.proctoring_state="warning"
    db.add(event);db.commit();return {"recorded":True,"tab_switch_count":attempt.tab_switch_count,"proctoring_state":attempt.proctoring_state}

@app.get("/api/admin/assessments/{assessment_id}/proctor-events")
def assessment_proctor_events(assessment_id:int,user:User=Depends(require_admin),db:Session=Depends(get_db)):
    assessment=db.get(Assessment,assessment_id)
    if not assessment or assessment.college_id!=user.college_id:raise HTTPException(404,"Assessment not found")
    rows=db.execute(select(ProctoringEvent,User).join(User,User.id==ProctoringEvent.user_id).where(ProctoringEvent.assessment_id==assessment_id,User.college_id==user.college_id).order_by(ProctoringEvent.created_at.desc()).limit(500)).all()
    return [{"event_type":e.event_type,"created_at":e.created_at,"student_id":s.id,"student_name":s.full_name,"details":json.loads(e.details_json)} for e,s in rows]

@app.get("/api/admin/faculty")
def list_faculty(user:User=Depends(require_admin),db:Session=Depends(get_db)):
    return [UserOut.model_validate(x) for x in db.scalars(select(User).where(User.college_id==user.college_id,User.role.in_(["admin","faculty"])).order_by(User.full_name))]

@app.post("/api/admin/faculty",status_code=201)
def create_faculty(data:FacultyCreateIn,user:User=Depends(require_admin),db:Session=Depends(get_db)):
    from .security import hash_password
    member=User(college_id=user.college_id,full_name=data.full_name,email=data.email,password_hash=hash_password(data.password),role="faculty")
    db.add(member)
    try:db.commit()
    except Exception:
        db.rollback();raise HTTPException(409,"An account with that email already exists")
    db.refresh(member);return UserOut.model_validate(member)

@app.patch("/api/admin/faculty/{faculty_id}")
def update_faculty(faculty_id:int,data:StudentUpdateIn,user:User=Depends(require_admin),db:Session=Depends(get_db)):
    member=db.get(User,faculty_id)
    if not member or member.college_id!=user.college_id or member.role!="faculty":raise HTTPException(404,"Faculty member not found")
    fields=data.model_dump(exclude_unset=True)
    if "full_name" in fields and fields["full_name"]:member.full_name=fields["full_name"]
    if "email" in fields and fields["email"]:member.email=fields["email"]
    if "is_active" in fields and fields["is_active"] is not None:member.is_active=fields["is_active"]
    try:db.commit()
    except Exception:
        db.rollback();raise HTTPException(409,"An account with that email already exists")
    db.refresh(member);return UserOut.model_validate(member)

@app.delete("/api/admin/faculty/{faculty_id}",status_code=204)
def delete_faculty(faculty_id:int,user:User=Depends(require_admin),db:Session=Depends(get_db)):
    member=db.get(User,faculty_id)
    if not member or member.college_id!=user.college_id or member.role!="faculty":raise HTTPException(404,"Faculty member not found")
    db.delete(member);db.commit();return Response(status_code=204)

WEB_ROOT = Path(__file__).resolve().parents[2] / "dist"

@app.get("/{requested_path:path}", include_in_schema=False)
def serve_frontend(requested_path: str):
    if requested_path.startswith("api/"):
        raise HTTPException(404, "API endpoint not found")
    if not WEB_ROOT.is_dir():
        raise HTTPException(404, "Frontend build not found")
    candidate = (WEB_ROOT / requested_path).resolve()
    if candidate.is_relative_to(WEB_ROOT.resolve()) and candidate.is_file():
        return FileResponse(candidate)
    index = WEB_ROOT / "index.html"
    if index.is_file():
        return FileResponse(index)
    raise HTTPException(404, "Frontend build not found")

