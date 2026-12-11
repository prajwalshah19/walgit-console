import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";

type Person = { id: number; name: string; email: string; owner: boolean };
type Org = { id: number; name: string; owner: boolean };
type Session = { user: Person; orgs: Org[] };
type Repo = { id: number; slug: string; description: string; internal: boolean; version: number };
type Grant = { repo_id: number; user_id: number; name: string; slug: string; role: string; version: number };
type Options = { repos: Repo[]; members: Person[]; grants: Grant[]; roles: { code: string; label: string }[] };
type Report = { people: number; repositories: number; permissions: number; rows: (Grant & { label: string; source: string; email: string })[] };
type Tab = "Access review" | "Direct grants" | "Repositories";
type Editor = { kind: "grant"; row?: Grant } | { kind: "repo"; row?: Repo } | { kind: "revoke"; row: Grant } | { kind: "delete"; row: Repo };

async function api<T>(url: string, method = "GET", body?: unknown): Promise<T> {
  const res = await fetch(url, { method, headers: { "Content-Type": "application/json", "X-Walgit-Client": "console" }, body: body ? JSON.stringify(body) : undefined });
  const data = await res.json();
  if (!res.ok) {
    if (res.status === 401 && url !== "/api/login") window.dispatchEvent(new Event("signed-out"));
    throw new Error(typeof data.detail === "string" ? data.detail : "Check your input and try again.");
  }
  return data;
}
function Logo() { return <div className="brand"><span className="mark" aria-hidden="true">⋈</span>walgit</div>; }
function Failure({ error }: { error: string }) { return error ? <p className="error" role="alert">{error}</p> : null; }

function Login({ done }: { done: () => void }) {
  const [error, fail] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); setBusy(true);
    try { await api("/api/login","POST",Object.fromEntries(new FormData(e.currentTarget))); done(); }
    catch (err) { fail(String(err)); } finally { setBusy(false); }
  }
  return <main className="login"><section><Logo/><h1>Access console</h1><form onSubmit={submit}>
    <label>Email<input name="email" type="email" defaultValue="prajwal@walgit.local" autoComplete="username" required/></label>
    <label>Password<input name="password" type="password" autoComplete="current-password" required autoFocus/></label>
    <Failure error={error}/><button className="primary" disabled={busy}>Sign in</button></form></section></main>;
}

function Modal({ title, close, children }: { title: string; close: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { const d = ref.current!; d.showModal(); return () => d.close(); },[]);
  return <dialog ref={ref} onCancel={close} aria-label={title}><header><h2>{title}</h2><button aria-label="Close dialog" onClick={close}>×</button></header>{children}</dialog>;
}

function EditForm({ editor, data, base, close, saved }: { editor: Editor; data: Options; base: string; close: () => void; saved: (msg: string) => void }) {
  const [error,fail] = useState(""); const [busy,setBusy] = useState(false);
  const {kind,row} = editor;
  const title = kind==="grant" ? row ? "Edit grant" : "Grant access" : kind==="repo" ? row ? "Edit repository" : "Create repository" : kind==="delete" ? "Delete repository" : "Revoke grant";
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); const f = new FormData(e.currentTarget); setBusy(true);
    try {
      if (editor.kind==="repo") {
        const r=editor.row;
        await api(base+"/repos"+(r?"/"+r.id+"?version="+r.version:""),r?"PATCH":"POST",{slug:f.get("slug"),description:f.get("description"),internal:f.get("internal")==="on"});
      } else if (editor.kind==="delete") {
        await api(base+"/repos/"+editor.row.id+"?version="+editor.row.version,"DELETE");
      } else {
        const g=editor.row;
        const path=base+"/grants"+(g?"/"+g.repo_id+"/"+g.user_id+"?version="+g.version:"");
        if (editor.kind==="revoke") await api(path,"DELETE");
        else if (g) await api(path,"PATCH",{role:f.get("role")});
        else await api(path,"POST",{repo_id:Number(f.get("repo")),user_id:Number(f.get("member")),role:f.get("role")});
      }
      saved(kind==="delete"?"Repository deleted.":kind==="revoke"?"Grant revoked.":"Changes saved.");
    } catch(err) { fail(String(err)); setBusy(false); }
  }
  return <Modal title={title} close={close}><form onSubmit={submit}>
    {editor.kind==="repo" && <><label>Repository name<input name="slug" required pattern="[a-z0-9][a-z0-9_\-]{0,62}" defaultValue={editor.row?.slug} placeholder="cache-node"/></label>
      <label>Description<input name="description" maxLength={300} defaultValue={editor.row?.description}/></label>
      <label className="check"><input type="checkbox" name="internal" defaultChecked={editor.row?.internal}/>Internal · all members can read</label></>}
    {editor.kind==="grant" && <>{editor.row ? <p>{editor.row.name} on <code>{editor.row.slug}</code></p> : <>
      <label>Repository<select aria-label="Repository" name="repo" required>{data.repos.map(r=><option key={r.id} value={r.id}>{r.slug}</option>)}</select></label>
      <label>Member<select aria-label="Member" name="member" required defaultValue=""><option value="" disabled>Choose a member</option>{data.members.map(m=><option key={m.id} value={m.id}>{m.name}</option>)}</select></label></>}
      <label>Role<select aria-label="Role" name="role" defaultValue={editor.row?.role}>{data.roles.map(r=><option key={r.code} value={r.code}>{r.label}</option>)}</select></label></>}
    {editor.kind==="delete" && <p>Delete <strong>{editor.row.slug}</strong> from the catalog? Its direct grants will also be removed.</p>}
    {editor.kind==="revoke" && <p>Remove {editor.row.name}’s direct grant on <strong>{editor.row.slug}</strong>? Inherited access still applies.</p>}
    <Failure error={error}/><footer><button type="button" onClick={close}>Cancel</button><button className="primary" disabled={busy}>{kind==="revoke"||kind==="delete"?title:"Save"}</button></footer>
  </form></Modal>;
}

function Workspace({ session, org, switchOrg }: { session: Session; org: Org; switchOrg: (id:number)=>void }) {
  const [tab,setTab] = useState<Tab>("Access review");
  const [data,setData] = useState<Options|null>(null), [report,setReport] = useState<Report|null>(null);
  const [repo,setRepo] = useState(""), [member,setMember] = useState(""), [role,setRole] = useState("");
  const [rev,reload] = useState(0), [error,fail] = useState(""), [notice,setNotice] = useState("");
  const [editor,edit] = useState<Editor|null>(null);
  const base="/api/org/"+org.id;
  useEffect(()=>{
    let active=true; fail(""); setData(null);
    api<Options>(base+"/options").then(d=>{if(active)setData(d);}).catch(e=>{if(active)fail(String(e));});
    return ()=>{active=false;};
  },[base,rev]);
  useEffect(()=>{
    let active=true; setReport(null);
    const q=new URLSearchParams();
    if(repo)q.set("repo",repo); if(member)q.set("member",member); if(role)q.set("role",role);
    api<Report>(base+"/review?"+q).then(r=>{if(active)setReport(r);}).catch(e=>{if(active)fail(String(e));});
    return ()=>{active=false;};
  },[base,rev,repo,member,role]);
  function navigate(next:Tab){setTab(next);setNotice("");}
  function saved(msg:string){edit(null);setNotice(msg);if(editor?.kind==="delete" && repo===String(editor.row.id))setRepo("");reload(v=>v+1);}
  const empty=<p className="empty">No matching records.</p>;
  return <div className="shell"><aside><Logo/><label className="orglabel">Organization<select value={org.id} onChange={e=>switchOrg(Number(e.target.value))}>{session.orgs.map(o=><option key={o.id} value={o.id}>{o.name}</option>)}</select></label>
    <nav>{(["Access review","Direct grants","Repositories"] as Tab[]).map((name,i)=><button key={name} className={tab===name?"selected":""} aria-current={tab===name?"page":undefined} onClick={()=>navigate(name)}><span aria-hidden="true">{["◫","⌘","▤"][i]}</span>{name}</button>)}</nav>
    <div className="account"><strong>{session.user.name}</strong><small>{org.owner?"Organization owner":"Member"}</small><button onClick={()=>api("/api/logout","POST").then(()=>location.reload()).catch(e=>fail(String(e)))}>Sign out</button></div></aside>
    <main className="work"><div className="crumb">{org.name} <span>/</span> Access console</div><header className="heading"><div><h1>{tab}</h1><p>{tab==="Access review"?"See who can access each repository and why.":tab==="Direct grants"?"Manage permissions assigned to individual members.":"Manage the organization’s repository catalog."}</p></div>
      {org.owner && tab!=="Repositories" && <button className="primary" disabled={!data?.repos.length} onClick={()=>edit({kind:"grant"})}>+ Grant access</button>}
      {org.owner && tab==="Repositories" && <button className="primary" onClick={()=>edit({kind:"repo"})}>+ Create repository</button>}</header>
    <Failure error={error}/>{error && <button onClick={()=>reload(v=>v+1)}>Retry</button>}{notice && <p role="status" className="notice">{notice}</p>}
    {data && tab==="Access review" && <><section className="filters">
      <label>Repository<select aria-label="Repository" value={repo} onChange={e=>setRepo(e.target.value)}><option value="">All repositories</option>{data.repos.map(r=><option key={r.id} value={r.id}>{r.slug}</option>)}</select></label>
      <label>Member<select aria-label="Member" value={member} onChange={e=>setMember(e.target.value)}><option value="">All visible members</option>{data.members.map(m=><option key={m.id} value={m.id}>{m.name}</option>)}</select></label>
      <label>Effective role<select aria-label="Effective role" value={role} onChange={e=>setRole(e.target.value)}><option value="">Any role</option>{data.roles.map(r=><option key={r.code} value={r.code}>{r.label}</option>)}</select></label>
      <button onClick={()=>{setRepo("");setMember("");setRole("");}}>Clear</button></section>
      {report && <><section className="metrics">{[["People",report.people],["Repositories",report.repositories],["Permissions",report.permissions]].map(([s,n])=><div key={s}><small>{s}</small><b>{n}</b></div>)}</section>
      <section className="panel"><h2>Effective access</h2><table><thead><tr><th>Member</th><th>Repository</th><th>Role</th><th>Granted through</th></tr></thead>
      <tbody>{report.rows.map(r=><tr key={r.repo_id+"-"+r.user_id}><td>{r.name}<small>{r.email}</small></td><td><code>{r.slug}</code></td><td><em>{r.label}</em></td><td>{r.source}</td></tr>)}</tbody></table>{!report.rows.length && empty}</section></>}</>}
    {data && tab==="Direct grants" && <section className="panel"><h2>Assigned permissions</h2><table><thead><tr><th>Member</th><th>Repository</th><th>Role</th>{org.owner&&<th>Actions</th>}</tr></thead><tbody>{data.grants.map(g=><tr key={g.repo_id+"-"+g.user_id}><td>{g.name}</td><td><code>{g.slug}</code></td><td><em>{g.role}</em></td>{org.owner&&<td><button onClick={()=>edit({kind:"grant",row:g})}>Edit</button> <button onClick={()=>edit({kind:"revoke",row:g})}>Revoke</button></td>}</tr>)}</tbody></table>{!data.grants.length&&empty}</section>}
    {data && tab==="Repositories" && <section className="panel"><h2>Repository catalog</h2><table><thead><tr><th>Repository</th><th>Visibility</th>{org.owner&&<th>Actions</th>}</tr></thead><tbody>{data.repos.map(r=><tr key={r.id}><td><code>{r.slug}</code><small>{r.description}</small></td><td>{r.internal?"Internal":"Private"}</td>{org.owner&&<td><button onClick={()=>edit({kind:"repo",row:r})}>Edit</button> <button onClick={()=>edit({kind:"delete",row:r})}>Delete</button></td>}</tr>)}</tbody></table>{!data.repos.length&&empty}</section>}
    {!data&&!error&&<p>Loading workspace…</p>}
    </main>{editor&&data&&<EditForm editor={editor} data={data} base={base} close={()=>edit(null)} saved={saved}/>}</div>;
}

export default function App(){
  const [session,setSession]=useState<Session|null>(null), [org,setOrg]=useState(0), [loading,setLoading]=useState(true), [error,fail]=useState("");
  async function load(){ try{const s=await api<Session>("/api/me");setSession(s);setOrg(s.orgs[0]?.id);}
    catch(e){if(!String(e).includes("Sign in to continue"))fail(String(e));}finally{setLoading(false);} }
  useEffect(()=>{const clear=()=>setSession(null);window.addEventListener("signed-out",clear);void load();return()=>window.removeEventListener("signed-out",clear);},[]);
  if(error)return <main><Failure error={error}/><button onClick={()=>location.reload()}>Retry</button></main>;
  if(loading)return <p>Loading console…</p>;
  if(!session)return <Login done={load}/>;
  const selected=session.orgs.find(o=>o.id===org);
  return selected?<Workspace key={org} session={session} org={selected} switchOrg={setOrg}/>:<p>No organization memberships.</p>;
}
