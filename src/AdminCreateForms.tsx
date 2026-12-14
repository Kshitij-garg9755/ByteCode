import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { CheckCircle2, Plus, Trash2, Upload, X } from 'lucide-react';
import { api, listAllQuestions } from './api';
import './admin-create-forms.css';

type FormProps = {
  onCancel: () => void;
  onSaved: () => void | Promise<void>;
  notify: (message: string) => void;
};

function FormShell({title,description,onCancel,children}:{title:string;description:string;onCancel:()=>void;children:ReactNode}){
  return <section className="panel admin-create-form">
    <div className="admin-create-head">
      <div><span className="eyebrow">ADD TO CAMPUS</span><h2>{title}</h2><p>{description}</p></div>
      <button className="icon-btn" type="button" aria-label="Close form" onClick={onCancel}><X size={17}/></button>
    </div>
    {children}
  </section>;
}

function FormField({label,wide=false,children}:{label:string;wide?:boolean;children:ReactNode}){
  return <label className={`admin-form-field ${wide?'admin-form-wide':''}`}><span>{label}</span>{children}</label>;
}

type ExtraCase={input_data:string;expected_output:string;time_limit_ms:number};

type QuestionDraft={
  title:string;topic:string;difficulty:string;statement:string;input_format:string;output_format:string;
  constraints:string;sample_input:string;sample_output:string;sample_explanation:string;companies:string;
  approach:string;hints:string;editorial:string;time_complexity:string;space_complexity:string;
  solution_python:string;solution_java:string;solution_cpp:string;is_published:boolean;time_limit_ms:number;
};

const EMPTY_QUESTION:QuestionDraft={
  title:'',topic:'',difficulty:'Medium',statement:'',input_format:'',output_format:'',constraints:'',
  sample_input:'',sample_output:'',sample_explanation:'',companies:'',approach:'',hints:'',editorial:'',
  time_complexity:'',space_complexity:'',solution_python:'',solution_java:'',solution_cpp:'',
  is_published:true,time_limit_ms:2000,
};

export function QuestionCreateForm({onCancel,onSaved,notify}:FormProps){
  const [draft,setDraft]=useState(EMPTY_QUESTION),[extraCases,setExtraCases]=useState<ExtraCase[]>([]),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const setField=<K extends keyof QuestionDraft,>(key:K,value:QuestionDraft[K])=>setDraft(current=>({...current,[key]:value}));
  const submit=async(event:FormEvent<HTMLFormElement>)=>{
    event.preventDefault();setError('');
    if(!draft.sample_output.trim()){setError('Add the sample output so students can run this question.');return}
    const hints=draft.hints.split('\n').map(value=>value.trim()).filter(Boolean);
    if(hints.length>5){setError('Add no more than five hints.');return}
    if(extraCases.some(test=>Boolean(test.input_data.trim()||test.expected_output.trim())&&!test.expected_output.trim())){setError('Every additional test case needs an expected output.');return}
    setBusy(true);
    try{
      const question=await api<{id:number}>('/questions',{method:'POST',body:JSON.stringify({
        title:draft.title.trim(),topic:draft.topic.trim(),difficulty:draft.difficulty,statement:draft.statement,
        input_format:draft.input_format,output_format:draft.output_format,constraints:draft.constraints,
        examples:[{input:draft.sample_input,output:draft.sample_output,explanation:draft.sample_explanation}],
        companies:draft.companies.split(',').map(value=>value.trim()).filter(Boolean),
        solution_python:draft.solution_python,solution_java:draft.solution_java,solution_cpp:draft.solution_cpp,
        approach:draft.approach,hints,editorial:draft.editorial,time_complexity:draft.time_complexity,
        space_complexity:draft.space_complexity,is_published:draft.is_published,
      })});
      try{
        await api(`/admin/questions/${question.id}/test-cases`,{method:'PUT',body:JSON.stringify({cases:[
          {input_data:draft.sample_input,expected_output:draft.sample_output,is_hidden:false,time_limit_ms:draft.time_limit_ms},
          ...extraCases.filter(test=>test.expected_output.trim()).map(test=>({...test,is_hidden:true})),
        ]})});
      }catch(testError){
        await onSaved();
        setError(`Question #${question.id} was saved, but its test cases could not be saved: ${testError instanceof Error?testError.message:'Request failed'}`);
        return;
      }
      await onSaved();notify('Question and sample tests saved.');onCancel();
    }catch(e){setError(e instanceof Error?e.message:'Could not save this question')}
    finally{setBusy(false)}
  };
  return <FormShell title="Add a DSA question" description="Enter the full problem, sample, and judging details here—no browser prompts." onCancel={onCancel}>
    <form className="admin-form-grid" onSubmit={submit}>
      <FormField label="QUESTION TITLE"><input required minLength={2} maxLength={250} value={draft.title} onChange={e=>setField('title',e.target.value)} placeholder="e.g. Add Two Numbers"/></FormField>
      <FormField label="TOPIC"><input required minLength={2} maxLength={80} value={draft.topic} onChange={e=>setField('topic',e.target.value)} placeholder="e.g. Linked Lists"/></FormField>
      <FormField label="DIFFICULTY"><select value={draft.difficulty} onChange={e=>setField('difficulty',e.target.value)}><option>Easy</option><option>Medium</option><option>Hard</option></select></FormField>
      <FormField label="COMPANIES (COMMA SEPARATED)"><input value={draft.companies} onChange={e=>setField('companies',e.target.value)} placeholder="e.g. Infosys, TCS"/></FormField>
      <FormField label="PROBLEM STATEMENT" wide><textarea required rows={5} value={draft.statement} onChange={e=>setField('statement',e.target.value)} placeholder="Write the complete problem statement"/></FormField>
      <FormField label="INPUT FORMAT"><textarea rows={3} value={draft.input_format} onChange={e=>setField('input_format',e.target.value)} placeholder="Describe the input format"/></FormField>
      <FormField label="OUTPUT FORMAT"><textarea rows={3} value={draft.output_format} onChange={e=>setField('output_format',e.target.value)} placeholder="Describe the expected output"/></FormField>
      <FormField label="CONSTRAINTS" wide><textarea rows={3} value={draft.constraints} onChange={e=>setField('constraints',e.target.value)} placeholder="List input limits and guarantees"/></FormField>
      <div className="admin-form-section admin-form-wide"><h3>Visible sample & test case</h3><p>This sample appears in the problem and is used by Run sample.</p></div>
      <FormField label="SAMPLE INPUT"><textarea rows={4} value={draft.sample_input} onChange={e=>setField('sample_input',e.target.value)} placeholder="Input passed to the solution"/></FormField>
      <FormField label="EXPECTED SAMPLE OUTPUT"><textarea required rows={4} value={draft.sample_output} onChange={e=>setField('sample_output',e.target.value)} placeholder="Expected output"/></FormField>
      <FormField label="SAMPLE EXPLANATION" wide><textarea rows={2} value={draft.sample_explanation} onChange={e=>setField('sample_explanation',e.target.value)} placeholder="Optional explanation for the sample"/></FormField>
      <div className="admin-form-section admin-form-wide"><h3>Additional hidden test cases</h3><p>Use these to evaluate submissions beyond the visible sample.</p></div>
      {extraCases.map((test,index)=><div className="admin-case-row admin-form-wide" key={index}>
        <FormField label={`HIDDEN TEST ${index+1} INPUT`}><textarea rows={3} value={test.input_data} onChange={e=>setExtraCases(items=>items.map((item,i)=>i===index?{...item,input_data:e.target.value}:item))}/></FormField>
        <FormField label="EXPECTED OUTPUT"><textarea rows={3} value={test.expected_output} onChange={e=>setExtraCases(items=>items.map((item,i)=>i===index?{...item,expected_output:e.target.value}:item))}/></FormField>
        <FormField label="TIME LIMIT (MS)"><input type="number" min={100} max={10000} value={test.time_limit_ms} onChange={e=>setExtraCases(items=>items.map((item,i)=>i===index?{...item,time_limit_ms:Number(e.target.value)}:item))}/></FormField>
        <button className="btn-outline admin-case-remove" type="button" onClick={()=>setExtraCases(items=>items.filter((_,i)=>i!==index))}><Trash2 size={14}/> Remove case</button>
      </div>)}
      <div className="admin-form-wide"><button className="btn-outline" type="button" onClick={()=>setExtraCases(items=>[...items,{input_data:'',expected_output:'',time_limit_ms:2000}])}><Plus size={14}/> Add hidden test case</button></div>
      <div className="admin-form-section admin-form-wide"><h3>Learning content</h3></div>
      <FormField label="APPROACH"><textarea rows={4} value={draft.approach} onChange={e=>setField('approach',e.target.value)} placeholder="Explain the intended approach"/></FormField>
      <FormField label="HINTS (ONE PER LINE, MAX 5)"><textarea rows={4} value={draft.hints} onChange={e=>setField('hints',e.target.value)} placeholder={'Hint 1\nHint 2'}/></FormField>
      <FormField label="EDITORIAL" wide><textarea rows={4} value={draft.editorial} onChange={e=>setField('editorial',e.target.value)} placeholder="Optional editorial explanation"/></FormField>
      <FormField label="TIME COMPLEXITY"><input value={draft.time_complexity} onChange={e=>setField('time_complexity',e.target.value)} placeholder="e.g. O(n)"/></FormField>
      <FormField label="SPACE COMPLEXITY"><input value={draft.space_complexity} onChange={e=>setField('space_complexity',e.target.value)} placeholder="e.g. O(1)"/></FormField>
      <FormField label="PYTHON SOLUTION"><textarea rows={5} value={draft.solution_python} onChange={e=>setField('solution_python',e.target.value)} placeholder="Admin-only reference solution"/></FormField>
      <FormField label="JAVA SOLUTION"><textarea rows={5} value={draft.solution_java} onChange={e=>setField('solution_java',e.target.value)} placeholder="Admin-only reference solution"/></FormField>
      <FormField label="C++ SOLUTION"><textarea rows={5} value={draft.solution_cpp} onChange={e=>setField('solution_cpp',e.target.value)} placeholder="Admin-only reference solution"/></FormField>
      <FormField label="SAMPLE TIME LIMIT (MS)"><input type="number" min={100} max={10000} required value={draft.time_limit_ms} onChange={e=>setField('time_limit_ms',Number(e.target.value))}/></FormField>
      <label className="admin-form-check admin-form-wide"><input type="checkbox" checked={draft.is_published} onChange={e=>setField('is_published',e.target.checked)}/> Publish this question to students</label>
      {error&&<div className="db-error admin-form-wide" role="alert">{error}</div>}
      <div className="admin-form-actions admin-form-wide"><button className="btn-outline" type="button" disabled={busy} onClick={onCancel}>Cancel</button><button className="btn-primary" type="submit" disabled={busy}><CheckCircle2 size={15}/>{busy?'Saving question...':'Save question and tests'}</button></div>
    </form>
  </FormShell>;
}

export function StudentCreateForm({onCancel,onSaved,notify,defaultBranch,defaultSemester,defaultBatch}:FormProps&{defaultBranch:string;defaultSemester:string;defaultBatch:string}){
  const [draft,setDraft]=useState({name:'',email:'',roll_number:'',branch:defaultBranch,semester:defaultSemester,batch:defaultBatch,password:''}),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const submit=async(event:FormEvent<HTMLFormElement>)=>{event.preventDefault();setError('');setBusy(true);try{await api('/admin/students',{method:'POST',body:JSON.stringify(draft)});await onSaved();notify(`${draft.name} added to the student directory.`);onCancel()}catch(e){setError(e instanceof Error?e.message:'Could not add student')}finally{setBusy(false)}};
  const importCsv=async(file:File)=>{setError('');setBusy(true);try{const form=new FormData();form.append('file',file);const result=await api<{created:number}>('/admin/import/students.csv',{method:'POST',body:form});await onSaved();notify(`${result.created} students imported.`)}catch(e){setError(e instanceof Error?e.message:'CSV import failed')}finally{setBusy(false)}};
  return <FormShell title="Add students" description="Enter a student below or choose a CSV file. Fields are shown directly on this page." onCancel={onCancel}>
    <form className="admin-form-grid" onSubmit={submit}>
      <FormField label="FULL NAME"><input required minLength={2} maxLength={160} autoComplete="name" value={draft.name} onChange={e=>setDraft({...draft,name:e.target.value})}/></FormField>
      <FormField label="COLLEGE EMAIL"><input required type="email" autoComplete="email" value={draft.email} onChange={e=>setDraft({...draft,email:e.target.value})}/></FormField>
      <FormField label="ROLL NUMBER"><input required maxLength={40} value={draft.roll_number} onChange={e=>setDraft({...draft,roll_number:e.target.value})}/></FormField>
      <FormField label="BRANCH"><select required value={draft.branch} onChange={e=>setDraft({...draft,branch:e.target.value})}><option value="">Select branch</option>{['Computer Science & Engineering','Information Technology','Electronics & Communication','Mechanical Engineering'].map(x=><option key={x}>{x}</option>)}</select></FormField>
      <FormField label="SEMESTER"><select required value={draft.semester} onChange={e=>setDraft({...draft,semester:e.target.value})}><option value="">Select semester</option>{['V','VI','VII','VIII'].map(x=><option key={x}>{x}</option>)}</select></FormField>
      <FormField label="BATCH"><input required maxLength={40} value={draft.batch} onChange={e=>setDraft({...draft,batch:e.target.value})}/></FormField>
      <FormField label="TEMPORARY PASSWORD"><input required type="password" minLength={10} maxLength={128} autoComplete="new-password" value={draft.password} onChange={e=>setDraft({...draft,password:e.target.value})}/></FormField>
      <div className="admin-form-file admin-form-wide"><label htmlFor="student-csv">BULK IMPORT CSV</label><input id="student-csv" type="file" accept=".csv,text/csv" disabled={busy} onChange={e=>{const file=e.target.files?.[0];if(file)void importCsv(file);e.currentTarget.value=''}}/><small>CSV import is optional; the file chooser is embedded in this form.</small></div>
      {error&&<div className="db-error admin-form-wide" role="alert">{error}</div>}
      <div className="admin-form-actions admin-form-wide"><button className="btn-outline" type="button" disabled={busy} onClick={onCancel}>Cancel</button><button className="btn-primary" type="submit" disabled={busy}><CheckCircle2 size={15}/>{busy?'Adding student...':'Add student'}</button></div>
    </form>
  </FormShell>;
}

export function FacultyCreateForm({onCancel,onSaved,notify}:FormProps){
  const [draft,setDraft]=useState({full_name:'',email:'',password:''}),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const submit=async(event:FormEvent<HTMLFormElement>)=>{event.preventDefault();setError('');setBusy(true);try{await api('/admin/faculty',{method:'POST',body:JSON.stringify(draft)});await onSaved();notify('Faculty account created. Share credentials securely.');onCancel()}catch(e){setError(e instanceof Error?e.message:'Could not create faculty account')}finally{setBusy(false)}};
  return <FormShell title="Add faculty member" description="Create a campus faculty account using the fields below." onCancel={onCancel}>
    <form className="admin-form-grid" onSubmit={submit}>
      <FormField label="FULL NAME"><input required minLength={2} maxLength={160} autoComplete="name" value={draft.full_name} onChange={e=>setDraft({...draft,full_name:e.target.value})}/></FormField>
      <FormField label="COLLEGE EMAIL"><input required type="email" autoComplete="email" value={draft.email} onChange={e=>setDraft({...draft,email:e.target.value})}/></FormField>
      <FormField label="TEMPORARY PASSWORD"><input required type="password" minLength={12} maxLength={128} autoComplete="new-password" value={draft.password} onChange={e=>setDraft({...draft,password:e.target.value})}/></FormField>
      {error&&<div className="db-error admin-form-wide" role="alert">{error}</div>}
      <div className="admin-form-actions admin-form-wide"><button className="btn-outline" type="button" disabled={busy} onClick={onCancel}>Cancel</button><button className="btn-primary" type="submit" disabled={busy}><CheckCircle2 size={15}/>{busy?'Creating account...':'Create faculty account'}</button></div>
    </form>
  </FormShell>;
}

type AssessmentQuestion={id:number;title:string;topic:string;is_published?:boolean};

export function AssessmentCreateForm({onCancel,onSaved,notify}:FormProps){
  const [draft,setDraft]=useState({title:'',kind:'DSA assessment',description:'',duration_minutes:60,total_marks:100,starts_at:'',ends_at:'',is_published:true}),[questions,setQuestions]=useState<AssessmentQuestion[]>([]),[selected,setSelected]=useState<number[]>([]),[search,setSearch]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState('');
  useEffect(()=>{let active=true;listAllQuestions(false).then(items=>{if(active)setQuestions(items.filter(item=>item.is_published))}).catch(e=>{if(active)setError(e instanceof Error?e.message:'Could not load questions')});return()=>{active=false}},[]);
  const filtered=questions.filter(question=>question.title.toLowerCase().includes(search.toLowerCase())||question.topic.toLowerCase().includes(search.toLowerCase()));
  const toggleQuestion=(id:number)=>setSelected(current=>current.includes(id)?current.filter(value=>value!==id):current.length>=100?current:[...current,id]);
  const submit=async(event:FormEvent<HTMLFormElement>)=>{event.preventDefault();setError('');if(!selected.length){setError('Select at least one question for this assessment.');return}setBusy(true);
    try{const assessment=await api<{id:number}>('/assessments',{method:'POST',body:JSON.stringify({...draft,starts_at:draft.starts_at||null,ends_at:draft.ends_at||null})});
      try{await api(`/assessments/${assessment.id}/questions`,{method:'PUT',body:JSON.stringify({question_ids:selected})})}
      catch(e){await onSaved();setError(`Assessment was created, but its questions could not be assigned: ${e instanceof Error?e.message:'Request failed'}`);return}
      await onSaved();notify('Assessment and selected questions saved.');onCancel();
    }catch(e){setError(e instanceof Error?e.message:'Could not create assessment')}finally{setBusy(false)}
  };
  return <FormShell title="Create assessment" description="Enter the assessment details and choose its questions below." onCancel={onCancel}>
    <form className="admin-form-grid" onSubmit={submit}>
      <FormField label="ASSESSMENT TITLE"><input required minLength={2} maxLength={200} value={draft.title} onChange={e=>setDraft({...draft,title:e.target.value})}/></FormField>
      <FormField label="ASSESSMENT TYPE"><input value={draft.kind} onChange={e=>setDraft({...draft,kind:e.target.value})}/></FormField>
      <FormField label="DESCRIPTION" wide><textarea rows={3} value={draft.description} onChange={e=>setDraft({...draft,description:e.target.value})}/></FormField>
      <FormField label="DURATION (MINUTES)"><input type="number" required min={1} max={600} value={draft.duration_minutes} onChange={e=>setDraft({...draft,duration_minutes:Number(e.target.value)})}/></FormField>
      <FormField label="TOTAL MARKS"><input type="number" required min={1} step="any" value={draft.total_marks} onChange={e=>setDraft({...draft,total_marks:Number(e.target.value)})}/></FormField>
      <FormField label="STARTS AT"><input type="datetime-local" value={draft.starts_at} onChange={e=>setDraft({...draft,starts_at:e.target.value})}/></FormField>
      <FormField label="ENDS AT"><input type="datetime-local" value={draft.ends_at} onChange={e=>setDraft({...draft,ends_at:e.target.value})}/></FormField>
      <div className="admin-form-section admin-form-wide"><h3>Choose questions</h3><p>{selected.length} selected · select up to 100 published questions.</p></div>
      <FormField label="SEARCH QUESTIONS" wide><input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Search title or topic"/></FormField>
      <div className="admin-question-picker admin-form-wide">{filtered.map(question=><label key={question.id}><input type="checkbox" checked={selected.includes(question.id)} onChange={()=>toggleQuestion(question.id)}/><span><strong>{question.title}</strong><small>{question.topic}</small></span></label>)}{!filtered.length&&<p>No published questions found.</p>}</div>
      <label className="admin-form-check admin-form-wide"><input type="checkbox" checked={draft.is_published} onChange={e=>setDraft({...draft,is_published:e.target.checked})}/> Publish this assessment to students</label>
      {error&&<div className="db-error admin-form-wide" role="alert">{error}</div>}
      <div className="admin-form-actions admin-form-wide"><button className="btn-outline" type="button" disabled={busy} onClick={onCancel}>Cancel</button><button className="btn-primary" type="submit" disabled={busy}><CheckCircle2 size={15}/>{busy?'Creating assessment...':'Create assessment'}</button></div>
    </form>
  </FormShell>;
}
