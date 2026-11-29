import { expect, test } from "@playwright/test";

const citizen = {
  id: 51, email: "engagement@example.test", full_name: "Engagement Citizen",
  role: "citizen", is_active: true, home_state_code: "LA", home_lga_code: "IKE",
};

test("signed-in readers can like, reply to a comment and share a public post", async ({ page }) => {
  const requests: string[] = [];
  await page.addInitScript(() => {
    window.localStorage.setItem("govconnectx_access_token", "engagement-e2e-token");
    Object.defineProperty(navigator, "share", { configurable: true, value: async () => undefined });
  });
  await page.route("**/api/v1/**", async route => {
    const url = new URL(route.request().url());
    const path = url.pathname;
    const method = route.request().method();
    if (path === "/api/v1/auth/me") return route.fulfill({ json: citizen });
    if (path === "/api/v1/preferences") return route.fulfill({ json: {
      email_notifications: true, in_app_notifications: true, sms_notifications: false,
      sms_consent_at: null, sms_consent_revoked_at: null, phone_number: null,
      phone_verified_at: null, preferred_language: "en", updated_at: "2026-11-29T12:00:00Z",
    } });
    if (path === "/api/v1/community-spaces/posts/17" && method === "GET") {
      return route.fulfill({ json: {
        id: 17, community_code: "IKE-01-A", author_user_id: 41,
        author: { id: 41, full_name: "Post Author" }, body: "A public update from Ikeja.",
        is_announcement: false, created_at: "2026-11-29T12:00:00Z",
        comment_count: 1, like_count: 0, share_count: 0, viewer_has_liked: false,
        state_code: "LA", state_name: "Lagos", lga_code: "IKE", lga_name: "Ikeja",
        images: [], attachments: [],
      } });
    }
    if (path === "/api/v1/community-spaces/posts/17/comments" && method === "GET") {
      return route.fulfill({ json: [{
        id: 70, post_id: 17, author_user_id: 41,
        author: { id: 41, full_name: "Comment Author" }, body: "Thanks for the update.",
        parent_comment_id: null, reply_count: 0, created_at: "2026-11-29T12:10:00Z",
      }] });
    }
    if (path === "/api/v1/community-spaces/posts/17/like" && method === "POST") {
      requests.push("like");
      return route.fulfill({ json: { post_id: 17, viewer_has_liked: true, like_count: 1 } });
    }
    if (path === "/api/v1/community-spaces/posts/17/share" && method === "POST") {
      requests.push("share");
      return route.fulfill({ json: { post_id: 17, share_count: 1, recorded: true } });
    }
    if (path === "/api/v1/community-spaces/posts/17/comments" && method === "POST") {
      requests.push("reply");
      const payload = route.request().postDataJSON() as { body: string; parent_comment_id: number };
      return route.fulfill({ status: 201, json: {
        id: 71, post_id: 17, author_user_id: citizen.id,
        author: { id: citizen.id, full_name: citizen.full_name }, body: payload.body,
        parent_comment_id: payload.parent_comment_id, reply_count: 0, created_at: "2026-11-29T12:20:00Z",
      } });
    }
    return route.fulfill({ status: 200, json: [] });
  });

  await page.goto("/community-posts/17");
  await expect(page.getByRole("heading", { name: "Post Author" })).toBeVisible();
  await page.getByRole("button", { name: /Like/ }).click();
  await expect(page.getByRole("button", { name: /Liked · 1/ })).toBeVisible();
  await page.getByRole("button", { name: /Reply/ }).click();
  await page.getByLabel("Write a reply").fill("A useful reply from another resident.");
  await page.getByRole("button", { name: "Post reply" }).click();
  await expect(page.getByText("A useful reply from another resident.")).toBeVisible();
  await page.getByRole("button", { name: /Share/ }).click();
  await expect(page.getByRole("button", { name: /Share · 1/ })).toBeVisible();
  expect(requests).toEqual(["like", "reply", "share"]);
});
