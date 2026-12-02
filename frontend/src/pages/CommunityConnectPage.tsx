import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../services/api";
import { useAuth } from "../state/AuthContext";
import CommunityContentReportsPanel from "../components/CommunityContentReportsPanel";
import type { GeographicState, LocalGovernmentArea, PublicCommunityFeedPost } from "../types/api";

type PostingCommunity = { code: string; name: string; ward_name: string; lga_code: string };
type DraftMedia = { file: File; previewUrl: string };

const MAX_ATTACHMENTS = 4;
const MAX_IMAGE_BYTES = 10 * 1024 * 1024;
const MAX_VIDEO_BYTES = 50 * 1024 * 1024;

function formatPostTime(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Date unavailable";
  const seconds = Math.round((date.getTime() - Date.now()) / 1000);
  if (Math.abs(seconds) < 60) return "just now";
  const units: [number, Intl.RelativeTimeFormatUnit][] = [
    [60, "minute"], [3600, "hour"], [86400, "day"],
  ];
  const absoluteSeconds = Math.abs(seconds);
  if (absoluteSeconds >= 7 * 86400) return date.toLocaleDateString();
  const [unitSize, unit] = [...units].reverse().find(([size]) => absoluteSeconds >= size) ?? units[0];
  return new Intl.RelativeTimeFormat("en", { numeric: "auto" }).format(Math.round(seconds / unitSize), unit);
}

export default function CommunityConnectPage() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [states, setStates] = useState<GeographicState[]>([]);
  const [lgas, setLgas] = useState<LocalGovernmentArea[]>([]);
  const [communities, setCommunities] = useState<PostingCommunity[]>([]);
  const [communityCode, setCommunityCode] = useState("");
  const [stateCode, setStateCode] = useState("");
  const [lgaCode, setLgaCode] = useState("");
  const [query, setQuery] = useState("");
  const [posts, setPosts] = useState<PublicCommunityFeedPost[]>([]);
  const [error, setError] = useState("");
  const [loadingStates, setLoadingStates] = useState(true);
  const [loadingLgas, setLoadingLgas] = useState(false);
  const [loadingFeed, setLoadingFeed] = useState(false);
  const [loadingCommunities, setLoadingCommunities] = useState(false);
  const [draft, setDraft] = useState("");
  const [media, setMedia] = useState<DraftMedia[]>([]);
  const [publishing, setPublishing] = useState(false);
  const [uploadStatus, setUploadStatus] = useState("");
  const [composerError, setComposerError] = useState("");
  const [composerNotice, setComposerNotice] = useState("");
  const cameraInput = useRef<HTMLInputElement>(null);
  const galleryInput = useRef<HTMLInputElement>(null);

  const mediaRef = useRef<DraftMedia[]>([]);
  useEffect(() => { mediaRef.current = media; }, [media]);
  useEffect(() => () => mediaRef.current.forEach(item => URL.revokeObjectURL(item.previewUrl)), []);

  useEffect(() => {
    let active = true;
    api.states().then(items => { if (active) { setStates(items); if (items.length) setStateCode(items[0].code); } })
      .catch(() => { if (active) setError("We could not load the state directory. Please refresh and try again."); })
      .finally(() => { if (active) setLoadingStates(false); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let active = true;
    setLgas([]);
    setLgaCode("");
    setCommunities([]);
    setCommunityCode("");
    if (!stateCode) { setLoadingLgas(false); return () => { active = false; }; }
    setLoadingLgas(true);
    api.lgas(stateCode).then(items => { if (active) setLgas(items); })
      .catch(() => { if (active) setError("We could not load LGAs for this state."); })
      .finally(() => { if (active) setLoadingLgas(false); });
    return () => { active = false; };
  }, [stateCode]);

  useEffect(() => {
    let active = true;
    setCommunities([]);
    setCommunityCode("");
    if (!stateCode || !lgaCode) { setLoadingCommunities(false); return () => { active = false; }; }
    setLoadingCommunities(true);
    api.publicCommunities(stateCode, lgaCode).then(items => {
      if (active) {
        setCommunities(items);
        if (items.length === 1) setCommunityCode(items[0].code);
      }
    }).catch(reason => {
      if (active) setComposerError(reason instanceof Error ? reason.message : "Posting destinations could not be loaded.");
    }).finally(() => { if (active) setLoadingCommunities(false); });
    return () => { active = false; };
  }, [stateCode, lgaCode]);

  useEffect(() => {
    let active = true;
    if (!stateCode) { setPosts([]); return () => { active = false; }; }
    setLoadingFeed(true);
    setError("");
    api.publicCommunityFeed(stateCode, lgaCode || undefined)
      .then(items => { if (active) setPosts(items); })
      .catch(reason => { if (active) setError(reason instanceof Error ? reason.message : "The public feed could not be loaded."); })
      .finally(() => { if (active) setLoadingFeed(false); });
    return () => { active = false; };
  }, [stateCode, lgaCode]);

  const selectedState = states.find(item => item.code === stateCode);
  const visibleLgas = useMemo(() => lgas.filter(item => item.name.toLowerCase().includes(query.trim().toLowerCase())), [lgas, query]);

  function addFiles(files: FileList | null) {
    if (!files?.length) return;
    setComposerError("");
    setComposerNotice("");
    const next = [...media];
    for (const file of Array.from(files)) {
      if (next.length >= MAX_ATTACHMENTS) {
        setComposerError(`You can attach up to ${MAX_ATTACHMENTS} photos or videos to one post.`);
        break;
      }
      const isImage = file.type === "image/jpeg" || file.type === "image/png";
      const isVideo = ["video/mp4", "video/quicktime", "video/webm"].includes(file.type);
      if (!isImage && !isVideo) {
        setComposerError("Choose a JPEG or PNG photo, or an MP4, MOV or WebM video.");
        continue;
      }
      if (file.size > (isImage ? MAX_IMAGE_BYTES : MAX_VIDEO_BYTES)) {
        setComposerError(isImage ? "Each photo must be 10 MB or smaller." : "Each video must be 50 MB or smaller.");
        continue;
      }
      next.push({ file, previewUrl: URL.createObjectURL(file) });
    }
    setMedia(next);
  }

  function removeMedia(index: number) {
    setMedia(current => {
      const removed = current[index];
      if (removed) URL.revokeObjectURL(removed.previewUrl);
      return current.filter((_, itemIndex) => itemIndex !== index);
    });
  }

  async function publishPost(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!user) { navigate("/login"); return; }
    if (!communityCode) { setComposerError("Choose a Local Government Area and community before publishing."); return; }
    if (!draft.trim()) { setComposerError("Add a short description so neighbours understand your update."); return; }
    setPublishing(true);
    setComposerError("");
    setComposerNotice("");
    try {
      const post = await api.createCommunityPost(communityCode, draft.trim());
      let failedUploads = 0;
      for (const [index, item] of media.entries()) {
        setUploadStatus(`Uploading attachment ${index + 1} of ${media.length}…`);
        try {
          if (item.file.type.startsWith("image/")) await api.uploadCommunityPostImage(post.id, item.file);
          else await api.uploadCommunityPostAttachment(post.id, item.file);
        } catch {
          failedUploads += 1;
        }
      }
      setUploadStatus("Refreshing the public feed…");
      try {
        const refreshed = await api.publicCommunityFeed(stateCode, lgaCode || undefined);
        setPosts(refreshed);
      } catch {
        setPosts(current => [post as PublicCommunityFeedPost, ...current]);
      }
      media.forEach(item => URL.revokeObjectURL(item.previewUrl));
      setDraft("");
      setMedia([]);
      setComposerNotice(failedUploads
        ? `Your post is live, but ${failedUploads} attachment(s) could not be uploaded. Please try adding those files again in a new post.`
        : "Your community update has been published.");
    } catch (reason) {
      setComposerError(reason instanceof Error ? reason.message : "Your post could not be published.");
    } finally {
      setPublishing(false);
      setUploadStatus("");
    }
  }

  return <main className="page-stack x-community">
    <header className="x-community-header">
      <div><p className="eyebrow">GOVCONNECTX · COMMUNITY CONNECT</p><h1>What's happening around you?</h1><p>Explore public updates and local conversations across Nigerian states and LGAs. Reading the feed does not require joining a chat.</p></div>
      <span className="x-community-mark" aria-hidden="true">G<span>×</span></span>
    </header>
    <div className="x-community-layout">
      <section className="x-community-main" aria-label="Public community feed">
        <div className="x-community-tabs"><button type="button" className={!lgaCode ? "active" : ""} onClick={() => setLgaCode("")}>State feed</button><button type="button" className={lgaCode ? "active" : ""} disabled={!lgaCode} onClick={() => setLgaCode(lgaCode)}>LGA feed</button></div>
        <section className="x-community-picker">
          <label htmlFor="community-state">Choose a state</label>
          <select id="community-state" value={stateCode} disabled={loadingStates} onChange={event => setStateCode(event.target.value)}>
            <option value="">{loadingStates ? "Loading states…" : "Select a state"}</option>
            {states.map(item => <option key={item.code} value={item.code}>{item.name}</option>)}
          </select>
          <p className="muted">Browse without sharing live GPS location or joining a group chat.</p>
        </section>
        {error && <p className="form-error" role="alert">{error}</p>}
        {stateCode && <section className="x-lga-section">
          <div className="x-section-heading"><div><p className="eyebrow">{lgaCode ? "LOCAL GOVERNMENT AREA FEED" : "STATEWIDE PUBLIC FEED"}</p><h2>{lgaCode ? lgas.find(item => item.code === lgaCode)?.name : selectedState?.name}</h2><p className="muted">Public posts from communities in {lgaCode ? "this LGA" : "this state"}.</p></div><span className="x-count">{lgaCode ? "LGA" : lgas.length + " LGAs"}</span></div>
          <label className="x-search-label" htmlFor="lga-search">Find an LGA feed</label>
          <input id="lga-search" type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder="Search Local Government Areas…" />
          {loadingLgas ? <p className="muted" role="status">Loading LGAs…</p> : visibleLgas.length ? <div className="x-lga-list">{visibleLgas.map(lga => <div className="x-lga-card-row" key={lga.code}>
            <button className={lga.code === lgaCode ? "x-lga-card selected" : "x-lga-card"} type="button" onClick={() => setLgaCode(lga.code)}>
              <span className="x-lga-avatar">{lga.name.slice(0, 1).toUpperCase()}</span><span className="x-lga-copy"><strong>{lga.name}</strong><small>{selectedState?.name} · Public feed</small></span><span className="x-lga-open">{lga.code === lgaCode ? "Viewing feed" : "View feed"} <b>→</b></span>
            </button>
            <button className="x-lga-open" type="button" onClick={() => navigate(`/community-chat/LGA-${lga.code}`)}>{lga.name} · Optional live chat →</button>
          </div>)}</div> : lgas.length ? <p className="muted">No LGAs match “{query.trim()}”. Try another search.</p> : <p className="muted">No LGAs are available for this state yet.</p>}
        </section>}

        <section className="x-composer-card" aria-label="Create a community post">
          <div className="x-composer-heading"><span className="x-feed-avatar">{user ? user.full_name.slice(0, 1).toUpperCase() : "G"}</span><div><strong>{user ? user.full_name : "Join the conversation"}</strong><small>Share a public update with your community</small></div></div>
          {user ? <form onSubmit={publishPost}>
            <label className="sr-only" htmlFor="community-post-draft">Write a community update</label>
            <textarea id="community-post-draft" value={draft} maxLength={5000} onChange={event => setDraft(event.target.value)} placeholder="What's happening in your area? Add helpful details…" />
            {media.length > 0 && <div className="x-composer-previews">{media.map((item, index) => <div className="x-composer-preview" key={item.previewUrl}>
              {item.file.type.startsWith("video/") ? <video src={item.previewUrl} controls preload="metadata" /> : <img src={item.previewUrl} alt={item.file.name} />}
              <button type="button" onClick={() => removeMedia(index)} aria-label={`Remove ${item.file.name}`}>×</button>
              <small>{item.file.name}</small>
            </div>)}</div>}
            <div className="x-composer-controls">
              <div className="x-composer-media-actions">
                <button type="button" className="button button-secondary" onClick={() => cameraInput.current?.click()} disabled={media.length >= MAX_ATTACHMENTS}>📷 Camera</button>
                <button type="button" className="button button-secondary" onClick={() => galleryInput.current?.click()} disabled={media.length >= MAX_ATTACHMENTS}>▧ Gallery</button>
                <span>{media.length}/{MAX_ATTACHMENTS} attachments</span>
              </div>
              <div className="x-composer-destination">
                <label htmlFor="post-community">Post to community</label>
                <select id="post-community" value={communityCode} onChange={event => setCommunityCode(event.target.value)} disabled={!lgaCode || loadingCommunities || !communities.length}>
                  <option value="">{!lgaCode ? "Choose an LGA first" : loadingCommunities ? "Loading communities…" : communities.length ? "Select a community" : "No active communities in this LGA"}</option>
                  {communities.map(item => <option key={item.code} value={item.code}>{item.name} · {item.ward_name}</option>)}
                </select>
              </div>
              <button className="button button-primary" type="submit" disabled={publishing || !draft.trim() || !communityCode}>{publishing ? "Publishing…" : "Publish post"}</button>
            </div>
            <input ref={cameraInput} className="x-file-input" type="file" accept="image/jpeg,image/png,video/mp4,video/quicktime,video/webm" capture="environment" onChange={event => { addFiles(event.target.files); event.target.value = ""; }} />
            <input ref={galleryInput} className="x-file-input" type="file" accept="image/jpeg,image/png,video/mp4,video/quicktime,video/webm" multiple onChange={event => { addFiles(event.target.files); event.target.value = ""; }} />
            <p className="x-composer-hint">JPEG/PNG photos up to 10 MB and MP4/MOV/WebM videos up to 50 MB each. Up to four attachments.</p>
          </form> : <p className="x-composer-signin">Sign in to publish an update. You can continue reading public posts without an account. <Link to="/login">Sign in</Link></p>}
          {publishing && <p className="x-composer-upload-status" role="status">{uploadStatus || "Publishing your update…"}</p>}
          {composerError && <p className="form-error" role="alert">{composerError}</p>}
          {composerNotice && <p className="form-success" role="status">{composerNotice}</p>}
        </section>

        <section className="x-public-feed" aria-label="Public posts" aria-live="polite" aria-busy={loadingFeed}>
          <div className="x-feed-heading"><h2>{lgaCode ? "LGA conversations" : "Latest across the state"}</h2><span>{posts.length} posts</span></div>
          {loadingFeed ? <p className="muted" role="status">Loading public posts…</p> : posts.length ? posts.map(post => <article className="x-feed-post" key={post.id}>
            <div className="x-feed-avatar">{post.author.full_name.slice(0, 1).toUpperCase()}</div><div className="x-feed-post-body">
              <div className="x-feed-meta"><strong>{post.author.full_name}</strong><span>{post.lga_name} · <time dateTime={post.created_at} title={new Date(post.created_at).toLocaleString()}>{formatPostTime(post.created_at)}</time></span></div>
              {post.is_announcement && <span className="x-announcement-label">Official announcement</span>}
              <Link className="x-feed-post-link" to={`/community-posts/${post.id}`}><p>{post.body}</p></Link>
              {((post.images?.length ?? 0) + (post.attachments?.length ?? 0)) > 0 && <div className="x-feed-media">
                {post.images?.map(image => <img key={image.id} src={api.communityPostMediaUrl(post.id, "images", image.id)} alt={image.original_filename} loading="lazy" />)}
                {post.attachments?.map(file => <video key={file.id} src={api.communityPostMediaUrl(post.id, "attachments", file.id)} controls preload="metadata" />)}
              </div>}
              <div className="x-feed-actions"><Link to={`/community-posts/${post.id}`}>♡ {post.like_count ?? 0} likes · {post.comment_count} comments · ↗ {post.share_count ?? 0} shares · View discussion</Link><span>Public discussion</span></div>
            </div>
          </article>) : <div className="x-feed-empty"><strong>No public posts here yet</strong><p>When neighbours share updates in this area, they will appear here. You can still explore other LGAs.</p></div>}
        </section>
      </section>
      <aside className="x-community-sidebar">
        <section className="x-sidebar-card"><h2>Explore openly</h2><p>Read public community updates without joining a live chat. Chat participation stays optional and separate.</p><ul><li>Choose a State or LGA</li><li>Read local announcements</li><li>Follow public conversations</li></ul></section>
        <section className="x-sidebar-card x-sidebar-highlight"><span className="eyebrow">LOCAL VOICES</span><h2>Every neighbourhood has a story.</h2><p>Stay informed about what is happening across your state and local government area.</p><Link to="/community-services">Explore community services →</Link></section>
      </aside>
    </div>
    {user && ["department_admin", "supervisor", "system_admin"].includes(user.role) && <CommunityContentReportsPanel />}
  </main>;
}
