import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { ImagePlus, MessageCircle, Send, Trash2, X } from 'lucide-react';
import { api, apiUrl } from './api';
import './messages.css';

type ChatMessage={
  id:number;
  student_id:number;
  sender_id:number;
  sender_name:string;
  sender_role:string;
  body:string;
  image_url:string|null;
  created_at:string;
  is_deleted:boolean;
  can_delete:boolean;
};

type ChatThread={
  student_id:number;
  student_name:string;
  roll_number:string|null;
  branch:string|null;
  last_message:ChatMessage;
};

function messageTime(value:string){
  return new Date(value).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'});
}

function MessageImage({messageId}:{messageId:number}){
  const [source,setSource]=useState('');
  const [failed,setFailed]=useState(false);
  useEffect(()=>{
    let active=true;
    let objectUrl='';
    const token=localStorage.getItem('cp-token');
    void fetch(apiUrl(`/chat/messages/${messageId}/image`),{headers:token?{Authorization:`Bearer ${token}`}:{}})
      .then(response=>{if(!response.ok)throw new Error('Image unavailable');return response.blob()})
      .then(blob=>{if(active){objectUrl=URL.createObjectURL(blob);setSource(objectUrl)}})
      .catch(()=>{if(active)setFailed(true)});
    return()=>{active=false;if(objectUrl)URL.revokeObjectURL(objectUrl)};
  },[messageId]);
  if(failed)return <span className="chat-image-error">Image unavailable</span>;
  if(!source)return <span className="chat-image-loading">Loading image…</span>;
  return <img className="chat-message-image" src={source} alt="Image attachment"/>;
}

export default function Messages({admin}:{admin:boolean}){
  const [threads,setThreads]=useState<ChatThread[]>([]);
  const [studentId,setStudentId]=useState<number|null>(null);
  const [messages,setMessages]=useState<ChatMessage[]>([]);
  const [body,setBody]=useState('');
  const [file,setFile]=useState<File|null>(null);
  const [preview,setPreview]=useState('');
  const [threadError,setThreadError]=useState('');
  const [messageError,setMessageError]=useState('');
  const [sending,setSending]=useState(false);
  const [confirmDeleteId,setConfirmDeleteId]=useState<number|null>(null);
  const [imageInputKey,setImageInputKey]=useState(0);
  const messagesRef=useRef<HTMLDivElement>(null);
  const shouldScrollRef=useRef(true);
  const requestIdRef=useRef(0);

  const refreshThreads=useCallback(async()=>{
    if(!admin)return;
    try{
      const items=await api<ChatThread[]>('/chat/threads');
      setThreads(items);
      setThreadError('');
      setStudentId(current=>current??items[0]?.student_id??null);
    }catch(error){
      setThreadError(error instanceof Error?error.message:'Could not load student conversations');
    }
  },[admin]);

  const refreshMessages=useCallback(async()=>{
    const requestId=++requestIdRef.current;
    if(admin&&studentId===null){setMessages([]);return}
    const query=admin?`?student_id=${studentId}`:'';
    try{
      const items=await api<ChatMessage[]>(`/chat/messages${query}`);
      if(requestId===requestIdRef.current){setMessages(items);setMessageError('')}
    }catch(error){
      if(requestId===requestIdRef.current)setMessageError(error instanceof Error?error.message:'Could not load messages');
    }
  },[admin,studentId]);

  useEffect(()=>{
    if(!admin)return;
    void refreshThreads();
    const interval=window.setInterval(()=>void refreshThreads(),3000);
    return()=>window.clearInterval(interval);
  },[admin,refreshThreads]);

  useEffect(()=>{
    void refreshMessages();
    const interval=window.setInterval(()=>void refreshMessages(),2500);
    return()=>{window.clearInterval(interval);requestIdRef.current+=1};
  },[refreshMessages]);

  useEffect(()=>{
    if(!file){setPreview('');return}
    const source=URL.createObjectURL(file);
    setPreview(source);
    return()=>URL.revokeObjectURL(source);
  },[file]);

  useEffect(()=>{
    if(shouldScrollRef.current&&messagesRef.current){
      messagesRef.current.scrollTo({top:messagesRef.current.scrollHeight,behavior:'smooth'});
    }
  },[messages]);

  const submit=async(event:FormEvent<HTMLFormElement>)=>{
    event.preventDefault();
    setMessageError('');
    if(!body.trim()&&!file){setMessageError('Write a message or attach an image.');return}
    if(admin&&studentId===null){setMessageError('Choose a student conversation first.');return}
    if(file&&file.size>5*1024*1024){setMessageError('Images must be 5 MB or smaller.');return}
    const form=new FormData();
    form.append('body',body);
    if(admin&&studentId!==null)form.append('student_id',String(studentId));
    if(file)form.append('file',file);
    setSending(true);
    try{
      await api<ChatMessage>('/chat/messages',{method:'POST',body:form});
      setBody('');
      setFile(null);
      setImageInputKey(value=>value+1);
      shouldScrollRef.current=true;
      await Promise.all([refreshMessages(),refreshThreads()]);
    }catch(error){
      setMessageError(error instanceof Error?error.message:'Message could not be sent');
    }finally{
      setSending(false);
    }
  };

  const removeMessage=async(messageId:number)=>{
    setMessageError('');
    try{
      await api(`/chat/messages/${messageId}`,{method:'DELETE'});
      setConfirmDeleteId(null);
      await Promise.all([refreshMessages(),refreshThreads()]);
    }catch(error){
      setMessageError(error instanceof Error?error.message:'Message could not be deleted');
    }
  };

  const selectedThread=threads.find(thread=>thread.student_id===studentId);
  const handleScroll=()=>{
    const element=messagesRef.current;
    if(element)shouldScrollRef.current=element.scrollHeight-element.scrollTop-element.clientHeight<120;
  };

  return <section className={`messages-page ${admin?'messages-admin':''}`}>
    {admin&&<aside className="chat-inbox">
      <header className="chat-inbox-head"><span className="chat-icon"><MessageCircle size={18}/></span><div><h1>Student messages</h1><p>Private campus support inbox</p></div></header>
      {threadError&&<div className="chat-error">{threadError}</div>}
      <div className="chat-thread-list">
        {threads.map(thread=><button type="button" className={`chat-thread ${studentId===thread.student_id?'chat-thread-active':''}`} key={thread.student_id} onClick={()=>{shouldScrollRef.current=true;setStudentId(thread.student_id);setConfirmDeleteId(null)}}>
          <span className="chat-avatar">{thread.student_name.trim().split(/\s+/).slice(0,2).map(part=>part[0]?.toUpperCase()).join('')}</span>
          <span className="chat-thread-copy"><strong>{thread.student_name}</strong><small>{thread.last_message.is_deleted?'Message removed':thread.last_message.body||'📷 Image'}</small></span>
          <time>{messageTime(thread.last_message.created_at)}</time>
        </button>)}
        {!threads.length&&!threadError&&<div className="chat-inbox-empty">Student conversations will appear here when someone sends the first message.</div>}
      </div>
    </aside>}
    <div className="chat-conversation">
      <header className="chat-conversation-head">
        <span className="chat-avatar">{admin?(selectedThread?.student_name.trim().split(/\s+/).slice(0,2).map(part=>part[0]?.toUpperCase()).join('')||'ST'):'BC'}</span>
        <div><h2>{admin?(selectedThread?.student_name||'Select a conversation'):'Campus admin'}</h2><p>{admin?(selectedThread?`${selectedThread.roll_number||'Student'}${selectedThread.branch?` · ${selectedThread.branch}`:''}`:'Student messages are private to your campus admins'):'Send a private message to your campus placement admins'}</p></div>
      </header>
      <div className="chat-messages" ref={messagesRef} onScroll={handleScroll}>
        {messageError&&<div className="chat-error chat-message-error" role="alert">{messageError}</div>}
        {!messages.length&&<div className="chat-empty"><span className="chat-empty-icon"><MessageCircle size={26}/></span><strong>{admin?'No messages in this conversation yet':'How can we help?'}</strong><p>{admin?'Reply to the student here.':'Tell the placement team about a question or problem. You can also attach an image.'}</p></div>}
        {messages.map(message=>{
          const mine=admin?message.sender_role!=='student':message.sender_role==='student';
          return <article className={`chat-message ${mine?'chat-message-mine':'chat-message-theirs'}`} key={message.id}>
            <div className="chat-bubble">
              {admin&&!mine&&<strong className="chat-sender">{message.sender_name}</strong>}
              {message.image_url&&!message.is_deleted&&<MessageImage messageId={message.id}/>}
              {message.body&&<p className={message.is_deleted?'chat-deleted':''}>{message.body}</p>}
              <footer><time>{messageTime(message.created_at)}</time>{message.can_delete&&<button type="button" className="chat-delete" aria-label="Delete message" onClick={()=>setConfirmDeleteId(current=>current===message.id?null:message.id)}><Trash2 size={13}/></button>}</footer>
              {confirmDeleteId===message.id&&<div className="chat-delete-confirm"><span>{admin?'Remove this message for everyone?':'Delete your message from your view?'}</span><button type="button" onClick={()=>void removeMessage(message.id)}>Confirm</button><button type="button" onClick={()=>setConfirmDeleteId(null)}>Cancel</button></div>}
            </div>
          </article>;
        })}
      </div>
      <form className="chat-composer" onSubmit={submit}>
        {preview&&<div className="chat-image-preview"><img src={preview} alt="Selected image preview"/><span>{file?.name}</span><button type="button" aria-label="Remove image" onClick={()=>{setFile(null);setImageInputKey(value=>value+1)}}><X size={15}/></button></div>}
        <div className="chat-compose-row">
          <label className="chat-attach" title="Attach an image"><ImagePlus size={19}/><input key={imageInputKey} type="file" accept="image/png,image/jpeg,image/webp" disabled={sending||admin&&studentId===null} onChange={event=>setFile(event.target.files?.[0]||null)}/></label>
          <textarea aria-label="Write a message" value={body} onChange={event=>setBody(event.target.value)} onKeyDown={event=>{if(event.key==='Enter'&&!event.shiftKey){event.preventDefault();event.currentTarget.form?.requestSubmit()}}} maxLength={4000} placeholder={admin&&!selectedThread?'Select a student to reply…':'Write a message…'} disabled={sending||admin&&studentId===null} rows={1}/>
          <button type="submit" className="chat-send" aria-label="Send message" disabled={sending||admin&&studentId===null||(!body.trim()&&!file)}><Send size={17}/></button>
        </div>
        <small>Enter to send · Shift+Enter for a new line · PNG/JPG/WebP up to 5 MB</small>
      </form>
    </div>
  </section>;
}
