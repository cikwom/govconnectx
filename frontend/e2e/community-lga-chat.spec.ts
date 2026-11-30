import { expect, test } from "@playwright/test";

const citizen = {
  id: 61, email: "lga-chat@example.test", full_name: "LGA Chat Citizen",
  role: "citizen", is_active: true, home_state_code: "LA", home_lga_code: "IKE",
};

test("LGA live chat is optional, separate from public posts, and refreshes its own room", async ({ page }) => {
  let lgaMessageReads = 0;
  let communityMessageReads = 0;
  let membershipActive = false;
  let liveSocket: { send: (message: string) => void } | undefined;

  await page.addInitScript(() => {
    window.localStorage.setItem("govconnectx_access_token", "lga-chat-e2e-token");
  });

  await page.route("**/api/v1/**", async route => {
    const url = new URL(route.request().url());
    const path = url.pathname;
    const method = route.request().method();
    if (path === "/api/v1/auth/me") return route.fulfill({ json: citizen });
    if (path === "/api/v1/preferences") return route.fulfill({ json: {
      email_notifications: true, in_app_notifications: true, sms_notifications: false,
      sms_consent_at: null, sms_consent_revoked_at: null, phone_number: null,
      phone_verified_at: null, preferred_language: "en", updated_at: "2026-11-30T00:00:00Z",
    } });
    if (path === "/api/v1/community-spaces/lgas/NG025011/chat/membership" && method === "GET") {
      return route.fulfill({ json: {
        room_code: "LGA-NG025011", lga_code: "NG025011", lga_name: "Otukpo",
        is_member: membershipActive, joined_at: membershipActive ? "2026-11-30T00:00:00Z" : null,
      } });
    }
    if (path === "/api/v1/community-spaces/lgas/NG025011/chat/membership" && method === "POST") {
      membershipActive = true;
      return route.fulfill({ json: {
        room_code: "LGA-NG025011", lga_code: "NG025011", lga_name: "Otukpo",
        is_member: true, joined_at: "2026-11-30T00:00:00Z",
      } });
    }
    if (path === "/api/v1/community-spaces/lgas/NG025011/chat/membership" && method === "DELETE") {
      membershipActive = false;
      return route.fulfill({ json: { room_code: "LGA-NG025011", is_member: false } });
    }
    if (path === "/api/v1/community-spaces/lgas/NG025011/chat/messages" && method === "GET") {
      lgaMessageReads += 1;
      return route.fulfill({ json: [] });
    }
    if (path.includes("/community-spaces/LGA-NG025011/chat/messages")) communityMessageReads += 1;
    return route.fulfill({ status: 200, json: [] });
  });

  await page.routeWebSocket("**/api/v1/community-spaces/lgas/NG025011/live", socket => {
    liveSocket = socket;
    socket.onMessage(message => {
      const payload = JSON.parse(String(message)) as { type?: string };
      if (payload.type === "authenticate") {
        socket.send(JSON.stringify({ type: "connected", room_code: "LGA-NG025011" }));
      }
    });
  });

  await page.goto("/community-chat/LGA-NG025011");
  await expect(page.getByRole("heading", { name: "Local conversations, when you choose." })).toBeVisible();
  await expect(page.getByText(/optional members-only chat, separate from the public State and LGA feeds/i)).toBeVisible();
  await expect(page.getByRole("button", { name: "Join LGA chat" })).toBeVisible();
  await expect(page.getByRole("link", { name: /Back to public Community Connect/ })).toBeVisible();

  await page.getByRole("button", { name: "Join LGA chat" }).click();
  await expect(page.getByText("Live", { exact: true })).toBeVisible();
  await expect.poll(() => lgaMessageReads).toBe(1);

  liveSocket?.send(JSON.stringify({ type: "chat_message_created", message_id: 7 }));
  await expect.poll(() => lgaMessageReads).toBe(2);
  expect(communityMessageReads).toBe(0);

  await page.getByRole("button", { name: "Leave LGA chat" }).click();
  await expect(page.getByText(/You have left this LGA chat/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Join LGA chat" })).toBeVisible();
});
