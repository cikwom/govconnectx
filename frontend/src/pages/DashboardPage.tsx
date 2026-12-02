import {useCallback,useEffect,useState} from "react";
import type {FormEvent} from "react";
import {Link} from "react-router-dom";
import {api} from "../services/api";
import type {Community,CreateReportPayload,GeographicState,GeographicWard,LocalGovernmentArea,Report} from "../types/api";
import {useAuth} from "../state/AuthContext";
import DepartmentPerformancePanel from "../components/DepartmentPerformancePanel";
import { useLanguage } from "../state/LanguageContext";

const dateFormat=(locale:string)=>new Intl.DateTimeFormat(locale,{dateStyle:"medium"});

export default function DashboardPage(){
  const {t,locale}=useLanguage();
  const formatDate=dateFormat(locale);
  const{user}=useAuth();
  const[reports,setReports]=useState<Report[]>([]);
  const[loading,setLoading]=useState(true);
  const[refreshing,setRefreshing]=useState(false);
  const[error,setError]=useState("");
  const[showForm,setShowForm]=useState(false);
  const load=useCallback(async()=>{setError("");setRefreshing(true);try{setReports(await api.reports())}catch(err){setError(err instanceof Error?err.message:"Could not load reports")}finally{setLoading(false);setRefreshing(false)}},[]);
  useEffect(()=>{void load()},[load]);
  const active=reports.filter(r=>!["RESOLVED","REJECTED"].includes(r.status)).length;
  const resolved=reports.filter(r=>r.status==="RESOLVED").length;
  async function submit(p:CreateReportPayload,file?:File){const created=await api.createReport(p);setShowForm(false);let uploadError="";if(file){try{await api.uploadReportAttachment(created.id,file)}catch(err){uploadError=err instanceof Error?err.message:"Photo upload failed"}}await load();if(uploadError)setError(`Report #${created.id} was submitted, but its photo could not be uploaded: ${uploadError}`)}
  return <>
    <section className="citizen-dashboard-banner"><div><p className="eyebrow">YOUR VOICE. YOUR COMMUNITY.</p><h2>{t("Progress starts with participation.")}</h2><p>{t("Keep track of the issues you have raised and the action that follows.")}</p></div><span className="dashboard-fist" aria-hidden="true">✊</span></section>
    {user?.role !== "citizen" && <DepartmentPerformancePanel/>}
    <section className="welcome-row"><div><p className="eyebrow">{t("Citizen Dashboard")}</p><h1>{t("Good day")}, {user?.full_name.split(" ")[0]}.</h1><p className="muted">{t("Here’s an overview of the reports connected to your account.")}</p></div><button className="button button-primary" onClick={()=>setShowForm(v=>!v)}>{showForm?t("Close form"):`+ ${t("Submit a report")}`}</button></section>
    <section className="stat-grid"><Stat label={t("Total reports")} value={reports.length} hint={t("Reports in your account")}/><Stat label={t("In progress")} value={active} hint={t("Awaiting action or review")}/><Stat label={t("Resolved")} value={resolved} hint={t("Marked as resolved")}/></section>
    {showForm&&<ReportForm onSubmit={submit} onCancel={()=>setShowForm(false)}/>}
    <section className="panel" aria-busy={loading||refreshing}><div className="panel-heading"><div><h2>{t("Your reports")}</h2><p className="muted">{t("Open a report to see its details, updates, and evidence.")}</p></div><button className="button button-quiet button-small" onClick={()=>void load()} disabled={refreshing}>{refreshing?t("Loading…"):t("Refresh")}</button></div>
      {error&&<div className="form-error" role="alert"><p>{error}</p><button className="button button-quiet button-small" onClick={()=>void load()} disabled={refreshing}>{t("Refresh")}</button></div>}
      {loading?<div className="empty-state" role="status" aria-live="polite">{t("Loading your reports…")}</div>:reports.length===0?<div className="empty-state"><div className="empty-icon">＋</div><h3>{t("No reports yet")}</h3><p>{t("When you submit a community issue, it will appear here.")}</p><button className="button button-primary" onClick={()=>setShowForm(true)}>{t("Submit your first report")}</button></div>:<div className="report-list">{reports.map(r=><Link className="report-row report-row-link" to={`/reports/${r.id}`} key={r.id}><div className="report-symbol">{r.category.slice(0,1).toUpperCase()}</div><div className="report-main"><div className="report-title-line"><h3>{r.title}</h3><span className={`status-badge status-${r.status.toLowerCase()}`}>{t(r.status)}</span></div><p>{r.category} · {r.address||(r.latitude!=null&&r.longitude!=null?`${r.latitude.toFixed(3)}, ${r.longitude.toFixed(3)}`:"Location description provided")}</p><small>Submitted {formatDate.format(new Date(r.created_at))} · Report #{r.id}</small></div><span className="report-open">{t("View details")} →</span></Link>)}</div>}
    </section>
  </>;
}

function Stat({label,value,hint}:{label:string;value:number;hint:string}){return <article className="stat-card"><span>{label}</span><strong>{value}</strong><small>{hint}</small></article>}

function ReportForm({onSubmit,onCancel}:{onSubmit:(p:CreateReportPayload,file?:File)=>Promise<void>;onCancel:()=>void}){
  const {t}=useLanguage();
  const[title,setTitle]=useState("");
  const[description,setDescription]=useState("");
  const[evidenceFile,setEvidenceFile]=useState<File|null>(null);
  const[evidencePreview,setEvidencePreview]=useState("");
  const[category,setCategory]=useState("Infrastructure");
  const[infrastructureType,setInfrastructureType]=useState("");
  const[otherInfrastructureDetails,setOtherInfrastructureDetails]=useState("");
  const isOtherInfrastructure=category==="Infrastructure"&&infrastructureType==="Others";
  const[latitude,setLatitude]=useState("");
  const[longitude,setLongitude]=useState("");
  const[address,setAddress]=useState("");
  const[states,setStates]=useState<GeographicState[]>([]);
  const[lgas,setLgas]=useState<LocalGovernmentArea[]>([]);
  const[wards,setWards]=useState<GeographicWard[]>([]);
  const[communities,setCommunities]=useState<Community[]>([]);
  const[stateCode,setStateCode]=useState("");
  const[lgaCode,setLgaCode]=useState("");
  const[wardCode,setWardCode]=useState("");
  const[communityCode,setCommunityCode]=useState("");
  const[error,setError]=useState("");
  const[busy,setBusy]=useState(false);
  const[gps,setGps]=useState<{latitude:number;longitude:number}|null>(null);
  const[gpsBusy,setGpsBusy]=useState(false);
  function captureLocation(){
    if(!navigator.geolocation){setError(t("This browser does not support location sharing."));return}
    setGpsBusy(true);setError("");
    navigator.geolocation.getCurrentPosition(position=>{
      const coords={latitude:position.coords.latitude,longitude:position.coords.longitude};
      setGps(coords);setLatitude(String(coords.latitude));setLongitude(String(coords.longitude));setGpsBusy(false);
    },()=>{setError(t("Location was not shared. You can enter the incident coordinates manually."));setGpsBusy(false)},{enableHighAccuracy:true,timeout:15000,maximumAge:60000});
  }
  useEffect(()=>{api.states().then(setStates).catch(()=>setError(t("Could not load the state directory.")))},[]);
  useEffect(()=>{if(!evidenceFile){setEvidencePreview("");return}const url=URL.createObjectURL(evidenceFile);setEvidencePreview(url);return()=>URL.revokeObjectURL(url)},[evidenceFile]);
  useEffect(()=>{setLgaCode("");setWardCode("");setCommunityCode("");setWards([]);setCommunities([]);if(!stateCode){setLgas([]);return}api.lgas(stateCode).then(setLgas).catch(()=>setError(t("Could not load LGAs for the selected state.")))},[stateCode]);
  useEffect(()=>{setWardCode("");setCommunityCode("");setCommunities([]);if(!lgaCode){setWards([]);return}api.wards(lgaCode).then(setWards).catch(()=>setError("Could not load wards for the selected LGA."))},[lgaCode]);
  useEffect(()=>{setCommunityCode("");if(!wardCode){setCommunities([]);return}api.communities(wardCode).then(setCommunities).catch(()=>setError("Could not load communities for the selected ward."))},[wardCode]);
  async function submit(e:FormEvent){
    e.preventDefault();setError("");setBusy(true);
    if((latitude.trim()==="")!==(longitude.trim()==="")){setError("Enter both map coordinates, or leave both blank.");setBusy(false);return}
    if(!latitude.trim()&&!longitude.trim()&&!address.trim()){setError("Enter a street, landmark, nearby building, or address if you do not want to share coordinates.");setBusy(false);return}
    try{const reportDescription=isOtherInfrastructure?`Infrastructure issue type: Others\nOther infrastructure problem: ${otherInfrastructureDetails.trim()}\n\n${description.trim()}`:description.trim();await onSubmit({title:title.trim(),description:reportDescription,category,latitude:latitude.trim()?Number(latitude):undefined,longitude:longitude.trim()?Number(longitude):undefined,gps_latitude:gps?.latitude,gps_longitude:gps?.longitude,address:address.trim()||undefined,incident_state_code:stateCode,incident_lga_code:lgaCode,incident_ward_code:wardCode||undefined,incident_community_code:communityCode||undefined},evidenceFile??undefined)}
    catch(err){setError(err instanceof Error?err.message:"Could not submit report")}
    finally{setBusy(false)}
  }
  return <section className="panel report-form-panel">
    <div className="panel-heading"><div><h2>{t("Submit a community report")}</h2><p className="muted">{t("Tell us what happened and select where the incident occurred. This can be different from your home area.")}</p></div></div>
    <form className="form-grid" onSubmit={submit}>
      <label className="field-wide">{t("Report title")}<input required maxLength={180} value={title} onChange={e=>setTitle(e.target.value)} placeholder="e.g. Large pothole on Market Road"/></label>
      <label>{t("Category")}<select value={category} onChange={e=>{setCategory(e.target.value);setInfrastructureType("");setOtherInfrastructureDetails("");}}>{["Infrastructure","Roads and Transport","Water and Sanitation","Electricity","Public Safety","Healthcare","Environment","Other"].map(v=><option key={v}>{t(v)}</option>)}</select></label>
      {category==="Infrastructure"&&<label>{t("Infrastructure issue")}<select required value={infrastructureType} onChange={e=>{setInfrastructureType(e.target.value);setOtherInfrastructureDetails("");}}><option value="">{t("Select infrastructure issue")}</option>{["Roads","Bridges","Drainage","Streetlights","Public facilities","Others"].map(v=><option key={v} value={v}>{t(v)}</option>)}</select></label>}
      {isOtherInfrastructure&&<label className="field-wide">{t("Describe the other infrastructure problem")}<textarea required rows={3} maxLength={3000} value={otherInfrastructureDetails} onChange={e=>setOtherInfrastructureDetails(e.target.value)} placeholder={t("Write the infrastructure problem you want to report…")}/></label>}
      <label className="field-wide">{t("Description")}<textarea required rows={4} value={description} onChange={e=>setDescription(e.target.value)} placeholder="Explain what happened, where it is, and how it affects the community."/></label>
      <div className="field-wide"><label>{t("Add a photo of the problem (optional)")}<input type="file" accept="image/jpeg,image/png,.jpg,.jpeg,.png" capture="environment" onChange={e=>{const file=e.target.files?.[0];if(!file){setEvidenceFile(null);return}if(!["image/jpeg","image/png"].includes(file.type)){setError(t("Choose a JPEG or PNG photo."));e.target.value="";return}if(file.size>10*1024*1024){setError(t("Photo must be 10 MB or smaller."));e.target.value="";return}setError("");setEvidenceFile(file)}}/></label><p className="muted">{t("Use your camera or choose a photo from your device. You can submit without a photo.")}</p>{evidencePreview&&<div className="report-evidence-preview"><img src={evidencePreview} alt={t("Selected report evidence preview")}/><button type="button" className="button button-quiet button-small" onClick={()=>setEvidenceFile(null)}>{t("Remove photo")}</button></div>}</div>
      <label>{t("Incident state or FCT")}<select required value={stateCode} onChange={e=>setStateCode(e.target.value)}><option value="">{t("Select state")}</option>{states.map(state=><option key={state.code} value={state.code}>{state.name}</option>)}</select></label>
      <label>{t("Incident LGA")}<select required disabled={!stateCode||lgas.length===0} value={lgaCode} onChange={e=>setLgaCode(e.target.value)}><option value="">{t("Select LGA")}</option>{lgas.map(lga=><option key={lga.code} value={lga.code}>{lga.name}</option>)}</select></label>
      <label>{t("Ward (optional)")}<select disabled={!lgaCode||wards.length===0} value={wardCode} onChange={e=>setWardCode(e.target.value)}><option value="">{t("Select ward if known")}</option>{wards.map(ward=><option key={ward.code} value={ward.code}>{ward.name}</option>)}</select></label>
      <label>{t("Community (optional)")}<select disabled={!wardCode||communities.length===0} value={communityCode} onChange={e=>setCommunityCode(e.target.value)}><option value="">{t("Select community if known")}</option>{communities.map(community=><option key={community.code} value={community.code}>{community.name}</option>)}</select></label>
      <div className="field-wide"><p className="muted">{t("Optional: share your device location to help administrators review the incident location. Your browser will ask for permission. You can continue without sharing it.")}</p><button type="button" className="button button-quiet button-small" onClick={captureLocation} disabled={gpsBusy}>{gpsBusy?t("Getting location…"):gps?t("Location shared — update location"):t("Use my current location")}</button>{gps&&<small className="muted">GPS captured: {gps.latitude.toFixed(5)}, {gps.longitude.toFixed(5)}. Your selected State and LGA will remain unchanged.</small>}</div>
      <label>{t("Latitude (optional)")}<input type="number" step="any" min="-90" max="90" value={latitude} onChange={e=>setLatitude(e.target.value)} placeholder="e.g. 6.5244"/></label>
      <label>{t("Longitude (optional)")}<input type="number" step="any" min="-180" max="180" value={longitude} onChange={e=>setLongitude(e.target.value)} placeholder="e.g. 3.3792"/></label>
      <label className="field-wide">{t("Street, landmark, nearby building or address")}<input required={!latitude.trim()&&!longitude.trim()} value={address} onChange={e=>setAddress(e.target.value)} placeholder="Street, area, LGA, state"/></label>
      {error&&<p className="form-error field-wide" role="alert">{error}</p>}
      <div className="form-actions field-wide"><button type="button" className="button button-quiet" onClick={onCancel}>{t("Cancel")}</button><button className="button button-primary" disabled={busy||!stateCode||!lgaCode||(category==="Infrastructure"&&!infrastructureType)||(isOtherInfrastructure&&!otherInfrastructureDetails.trim())}>{busy?t("Submitting…"):t("Submit report")}</button></div>
    </form>
  </section>;
}
