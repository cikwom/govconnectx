import { expect, test } from "@playwright/test";

const citizen = {
  id: 41, email: "citizen@example.test", full_name: "Test Citizen",
  role: "citizen", is_active: true, home_state_code: "LA", home_lga_code: "IKE",
};

test("signed-in citizen can preview and publish a photo to the public LGA feed without joining chat", async ({ page }) => {
  const uploads: string[] = [];
  let createdBody = "";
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
    if (path === "/api/v1/auth/login") {
      return route.fulfill({ json: { access_token: "composer-e2e-token", token_type: "bearer", user: citizen } });
    }
    if (path === "/api/v1/locations/states") {
      return route.fulfill({ json: [{ code: "LA", name: "Lagos", geopolitical_zone: "South West" }] });
    }
    if (path === "/api/v1/locations/states/LA/lgas") {
      return route.fulfill({ json: [{ code: "IKE", name: "Ikeja", state_code: "LA" }] });
    }
    if (path === "/api/v1/community-spaces/public-communities") {
      return route.fulfill({ json: [{ code: "IKE-01-A", name: "Alausa", ward_name: "Ikeja Central", lga_code: "IKE" }] });
    }
    if (path === "/api/v1/community-spaces/public-feed") {
      return route.fulfill({ json: createdBody ? [{
        id: 99, community_code: "IKE-01-A", author_user_id: citizen.id,
        author: { id: citizen.id, full_name: citizen.full_name }, body: createdBody,
        is_announcement: false, created_at: "2026-11-29T12:00:00Z", comment_count: 0,
        state_code: "LA", state_name: "Lagos", lga_code: "IKE", lga_name: "Ikeja",
        images: [{ id: 501, content_type: "image/jpeg", original_filename: "street.jpg" }], attachments: [],
      }] : [] });
    }
    if (path === "/api/v1/community-spaces/IKE-01-A/posts" && method === "POST") {
      createdBody = (route.request().postDataJSON() as { body: string }).body;
      return route.fulfill({ status: 201, json: {
        id: 99, community_code: "IKE-01-A", author_user_id: citizen.id,
        author: { id: citizen.id, full_name: citizen.full_name }, body: createdBody,
        is_announcement: false, created_at: "2026-11-29T12:00:00Z", comment_count: 0,
      } });
    }
    if (path === "/api/v1/community-spaces/posts/99/images" && method === "POST") {
      uploads.push("image");
      return route.fulfill({ status: 201, json: {
        id: 501, post_id: 99, uploaded_by_user_id: citizen.id,
        original_filename: "street.jpg", content_type: "image/jpeg", size_bytes: 8,
        created_at: "2026-11-29T12:00:00Z",
      } });
    }
    return route.fulfill({ status: 200, json: [] });
  });

  await page.addInitScript(() => window.localStorage.setItem("govconnectx_access_token", "composer-e2e-token"));
  await page.goto("/community-connect");
  await expect(page.getByLabel("Choose a state")).toBeVisible();
  await expect(page.getByLabel("Choose a state")).toBeEnabled();
  await page.getByLabel("Choose a state").selectOption("LA");
  await page.getByRole("button", { name: /Ikeja/ }).first().click();
  await expect(page.getByLabel("Post to community")).toBeEnabled();
  await page.getByLabel("Write a community update").fill("A damaged streetlight beside the market needs attention.");

  await page.locator('input[type="file"][multiple]').setInputFiles({
    name: "street.jpg", mimeType: "image/jpeg", buffer: Buffer.from("jpegdata"),
  });
  await expect(page.getByAltText("street.jpg")).toBeVisible();
  await expect(page.getByRole("button", { name: "Remove street.jpg" })).toBeVisible();
  await page.getByRole("button", { name: "Publish post" }).click();

  await expect(page.getByText("Your community update has been published.")).toBeVisible();
  await expect(page.getByText("A damaged streetlight beside the market needs attention.")).toBeVisible();
  await expect(page.locator("time[datetime=\"2026-11-29T12:00:00Z\"]")).toContainText(/day|yesterday/);
  expect(uploads).toEqual(["image"]);
});

test("anonymous visitors can read the public feed but are asked to sign in to post", async ({ page }) => {
  await page.route("**/api/v1/**", async route => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/v1/locations/states") return route.fulfill({ json: [{ code: "LA", name: "Lagos", geopolitical_zone: "South West" }] });
    if (path === "/api/v1/locations/states/LA/lgas") return route.fulfill({ json: [{ code: "IKE", name: "Ikeja", state_code: "LA" }] });
    if (path === "/api/v1/community-spaces/public-feed") return route.fulfill({ json: [] });
    return route.fulfill({ status: 200, json: [] });
  });
  await page.goto("/community-connect");
  await expect(page.getByText(/Sign in to publish an update/)).toBeVisible();
  await page.getByLabel("Find an LGA feed").fill("No matching LGA");
  await expect(page.getByText(/No LGAs match/)).toBeVisible();
  await expect(page.getByRole("region", { name: "Create a community post" }).getByRole("link", { name: "Sign in" })).toBeVisible();
});
