import { useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../services/api";
import { useAuth } from "../state/AuthContext";
import type { CommunityPostComment, PublicCommunityPostDetail } from "../types/api";

export default function CommunityPostDetailPage() {
  const { postId } = useParams();
  const { user, loading: authLoading } = useAuth();
  const [post, setPost] = useState<PublicCommunityPostDetail | null>(null);
  const [comments, setComments] = useState<CommunityPostComment[]>([]);
  const [body, setBody] = useState("");
  const [replyTo, setReplyTo] = useState<number | null>(null);
  const [sharing, setSharing] = useState(false);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let active = true;
    const id = Number(postId);
    if (!Number.isInteger(id) || id < 1) {
      setError("This community post could not be found.");
      setLoading(false);
      return () => { active = false; };
    }
    Promise.all([api.publicCommunityPost(id), api.publicCommunityPostComments(id)])
      .then(([postData, commentData]) => {
        if (!active) return;
        setPost(postData);
        setComments(commentData);
      })
      .catch(reason => { if (active) setError(reason instanceof Error ? reason.message : "This discussion could not be loaded."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [postId]);

  async function submitComment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!post || !body.trim()) return;
    setSubmitting(true);
    setError("");
    setNotice("");
    try {
      const created = await api.addPublicCommunityPostComment(post.id, body.trim(), replyTo ?? undefined);
      setComments(current => [...current, created]);
      setPost(current => current ? { ...current, comment_count: current.comment_count + 1 } : current);
      setBody("");
      setReplyTo(null);
      setNotice(replyTo ? "Your reply has been published." : "Your comment has been published.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Your comment could not be published.");
    } finally {
      setSubmitting(false);
    }
  }

  async function reportContent(targetType: "post" | "comment", targetId: number) {
    if (!user) { window.location.assign("/login"); return; }
    const reason = window.prompt("Why are you reporting this content? Enter: spam, harassment, misinformation, inappropriate, personal_information, or other");
    if (!reason) return;
    const details = window.prompt("Add optional context for the moderation team (or leave blank):") ?? "";
    try {
      const result = await api.reportCommunityContent(targetType, targetId, reason.trim(), details);
      setNotice(result.message);
      setError("");
    } catch (reasonError) {
      setError(reasonError instanceof Error ? reasonError.message : "The report could not be submitted.");
    }
  }

  async function toggleLike() {
    if (!post) return;
    if (!user) { window.location.assign("/login"); return; }
    try {
      const result = post.viewer_has_liked ? await api.unlikePublicCommunityPost(post.id) : await api.likePublicCommunityPost(post.id);
      setPost(current => current ? { ...current, viewer_has_liked: result.viewer_has_liked, like_count: result.like_count } : current);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Your reaction could not be saved."); }
  }
  async function sharePost() {
    if (!post || sharing) return;
    setSharing(true);
    try {
      const data = { title: "GovConnectX community update", text: post.body, url: window.location.href };
      if (navigator.share) await navigator.share(data); else await navigator.clipboard.writeText(window.location.href);
      if (user) {
        const result = await api.recordPublicCommunityPostShare(post.id);
        setPost(current => current ? { ...current, share_count: result.share_count } : current);
      } else setNotice("Post link shared. Sign in to have your share included in activity counts.");
    } catch (reason) {
      if (reason instanceof Error && reason.name === "AbortError") return;
      setError(reason instanceof Error ? reason.message : "The post link could not be shared.");
    } finally { setSharing(false); }
  }

  return <main className="page-stack x-post-detail">
    <Link className="x-post-back" to="/community-connect">← Back to Community Connect</Link>
    {loading || authLoading ? <p role="status">Loading discussion…</p> : error && !post ? <p className="form-error" role="alert">{error}</p> : post && <>
      <article className="x-post-detail-card">
        <p className="eyebrow">{post.is_announcement ? "OFFICIAL ANNOUNCEMENT" : "PUBLIC COMMUNITY POST"}</p>
        <h1>{post.author.full_name}</h1>
        <p className="x-post-location">{post.lga_name}, {post.state_name} · {new Date(post.created_at).toLocaleString()}</p>
        <p className="x-post-detail-body">{post.body}</p>
        {user && <button type="button" className="x-reply-trigger" onClick={() => void reportContent("post", post.id)}>Report post</button>}
        <div className="x-feed-actions x-post-engagement"><button type="button" onClick={toggleLike} aria-pressed={Boolean(post.viewer_has_liked)}>{post.viewer_has_liked ? "♥ Liked" : "♡ Like"} · {post.like_count ?? 0}</button><span>{post.comment_count} comments</span><button type="button" onClick={sharePost} disabled={sharing}>{sharing ? "Sharing…" : "↗ Share"} · {post.share_count ?? 0}</button></div>
        {((post.images?.length ?? 0) + (post.attachments?.length ?? 0)) > 0 && <div className="x-feed-media x-post-detail-media">
          {post.images?.map(image => <img key={image.id} src={api.communityPostMediaUrl(post.id, "images", image.id)} alt={image.original_filename} />)}
          {post.attachments?.map(file => <video key={file.id} src={api.communityPostMediaUrl(post.id, "attachments", file.id)} controls preload="metadata" />)}
        </div>}
      </article>
      <section className="x-comments-card" aria-labelledby="comments-heading">
        <h2 id="comments-heading">Comments ({comments.length})</h2>
        {comments.filter(comment => !comment.parent_comment_id).length ? <div className="x-comments-list">{comments.filter(comment => !comment.parent_comment_id).map(comment => <article className="x-comment-item" key={comment.id}><div className="x-comment-meta"><strong>{comment.author.full_name}</strong><span>{new Date(comment.created_at).toLocaleString()}</span></div><p>{comment.body}</p>{user && <button type="button" className="x-reply-trigger" onClick={() => void reportContent("comment", comment.id)}>Report comment</button>}<button type="button" className="x-reply-trigger" onClick={() => { setReplyTo(comment.id); setBody(""); }}>Reply · {comment.reply_count ?? comments.filter(reply => reply.parent_comment_id === comment.id).length}</button><div className="x-comment-replies">{comments.filter(reply => reply.parent_comment_id === comment.id).map(reply => <article className="x-comment-item x-comment-reply" key={reply.id}><div className="x-comment-meta"><strong>{reply.author.full_name}</strong><span>{new Date(reply.created_at).toLocaleString()}</span></div><p>{reply.body}</p>{user && <button type="button" className="x-reply-trigger" onClick={() => void reportContent("comment", reply.id)}>Report reply</button>}</article>)}</div></article>)}</div> : <p className="muted">No comments yet. Start a helpful conversation.</p>}
        {user ? <form className="x-comment-form" onSubmit={submitComment}>
          <label htmlFor="community-comment">{replyTo ? "Write a reply" : "Add your comment"}</label>
          {replyTo && <p className="muted">Replying to a comment. <button type="button" onClick={() => setReplyTo(null)}>Cancel reply</button></p>}
          <textarea id="community-comment" value={body} maxLength={2000} onChange={event => setBody(event.target.value)} placeholder="Share a useful, respectful response…" required />
          <button className="button button-primary" type="submit" disabled={submitting || !body.trim()}>{submitting ? "Publishing…" : replyTo ? "Post reply" : "Post comment"}</button>
        </form> : <p className="x-comment-signin">You can read all comments without an account. <Link to="/login">Sign in</Link> to join the discussion.</p>}
        {error && <p className="form-error" role="alert">{error}</p>}
        {notice && <p className="form-success" role="status">{notice}</p>}
      </section>
    </>}
  </main>;
}
