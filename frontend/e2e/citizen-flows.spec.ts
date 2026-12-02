import { expect, test } from "@playwright/test";

const citizen = {
  id: 41, email: "citizen@example.test", full_name: "Test Citizen",
  role: "citizen", is_active: true, home_state_code: "LA", home_lga_code: "IKE",
};
const states = [
  { code: "LA", name: "Lagos", geopolitical_zone: "South West" },
  { code: "AB", name: "Abia", geopolitical_zone: "South East" },
];
const lgas = [{ code: "IKE", name: "Ikeja", state_code: "LA" }];
const wards = [{ code: "IKE-01", name: "Ikeja Central", lga_code: "IKE" }];
const communities = [{ code: "IKE-01-A", name: "Alausa", ward_code: "IKE-01" }];

test("citizen registration submits the selected state and LGA", async ({ page }) => {
  const registrations: Record<string, unknown>[] = [];
  await page.route("http://localhost:8000/api/v1/**", async route => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/v1/locations/states") return route.fulfill({ json: states });
    if (path === "/api/v1/locations/states/LA/lgas") return route.fulfill({ json: lgas });
    if (path === "/api/v1/preferences") return route.fulfill({ json: {
      email_notifications: true, in_app_notifications: true, sms_notifications: false,
      sms_consent_at: null, sms_consent_revoked_at: null, phone_number: null,
      phone_verified_at: null, preferred_language: "en", updated_at: "2026-11-17T12:00:00Z",
    } });
    if (path === "/api/v1/auth/register" && route.request().method() === "POST") {
      registrations.push(route.request().postDataJSON() as Record<string, unknown>);
      return route.fulfill({ status: 201, json: citizen });
    }
    if (path === "/api/v1/auth/login") {
      return route.fulfill({ json: { access_token: "e2e-test-token", token_type: "bearer", user: citizen } });
    }
    return route.fulfill({ status: 200, json: [] });
  });

  await page.goto("/register");
  await page.getByLabel("Full name").fill("Test Citizen");
  await page.getByLabel("Email address").fill("citizen@example.test");
  await page.getByLabel("Password").fill("StrongTestPassword123");
  await page.getByLabel("State or FCT").selectOption("LA");
  await page.getByLabel("Local Government Area").selectOption("IKE");
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Create account" }).click();

  await expect(page).toHaveURL(/\/dashboard$/);
  expect(registrations).toHaveLength(1);
  expect(registrations[0]).toMatchObject({
    email: "citizen@example.test", home_state_code: "LA", home_lga_code: "IKE",
  });
});

test("citizen signs in and submits a report with state, LGA, ward and community", async ({ page }) => {
  let created: Record<string, unknown> | undefined;
  let reports: Record<string, unknown>[] = [];
  await page.route("http://localhost:8000/api/v1/**", async route => {
    const path = new URL(route.request().url()).pathname;
    const method = route.request().method();
    if (path === "/api/v1/locations/states") return route.fulfill({ json: states });
    if (path === "/api/v1/locations/states/LA/lgas") return route.fulfill({ json: lgas });
    if (path === "/api/v1/locations/lgas/IKE/wards") return route.fulfill({ json: wards });
    if (path === "/api/v1/locations/wards/IKE-01/communities") return route.fulfill({ json: communities });
    if (path === "/api/v1/preferences") return route.fulfill({ json: {
      email_notifications: true, in_app_notifications: true, sms_notifications: false,
      sms_consent_at: null, sms_consent_revoked_at: null, phone_number: null,
      phone_verified_at: null, preferred_language: "en", updated_at: "2026-11-17T12:00:00Z",
    } });
    if (path === "/api/v1/auth/login") {
      return route.fulfill({ json: { access_token: "e2e-test-token", token_type: "bearer", user: citizen } });
    }
    if (path === "/api/v1/reports" && method === "GET") return route.fulfill({ json: reports });
    if (path === "/api/v1/reports" && method === "POST") {
      created = route.request().postDataJSON() as Record<string, unknown>;
      const report = {
        id: 701, ...created, address: created.address ?? null, status: "SUBMITTED",
        sla_due_at: null, resolved_at: null,
        created_at: "2026-11-17T12:00:00Z", updated_at: "2026-11-17T12:00:00Z",
      };
      reports = [report];
      return route.fulfill({ status: 201, json: report });
    }
    return route.fulfill({ status: 200, json: [] });
  });

  await page.goto("/login");
  await page.getByLabel("Email address").fill("citizen@example.test");
  await page.getByLabel("Password").fill("StrongTestPassword123");
  await page.getByRole("button", { name: /Sign in to GovConnect/ }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
  await expect(page.getByRole("heading", { name: /Good day/ })).toBeVisible();

  await page.getByRole("button", { name: /Submit a report/ }).click();
  await page.getByLabel("Report title").fill("Blocked drainage on Market Road");
  await page.getByLabel("Description").fill("Floodwater is collecting beside the market after rainfall.");
  await page.getByLabel("Infrastructure issue").selectOption("Drainage");
  await page.getByLabel("Incident state or FCT").selectOption("LA");
  await page.getByLabel("Incident LGA").selectOption("IKE");
  await page.getByLabel("Ward (optional)").selectOption("IKE-01");
  await page.getByLabel("Community (optional)").selectOption("IKE-01-A");
  await page.getByLabel("Latitude (optional)").fill("6.6018");
  await page.getByLabel("Longitude (optional)").fill("3.3515");
  await page.getByRole("button", { name: "Submit report" }).click();

  await expect(page.getByRole("heading", { name: "Blocked drainage on Market Road" })).toBeVisible();
  expect(created).toMatchObject({
    title: "Blocked drainage on Market Road",
    incident_state_code: "LA", incident_lga_code: "IKE",
    incident_ward_code: "IKE-01", incident_community_code: "IKE-01-A",
    latitude: 6.6018, longitude: 3.3515,
  });
});


test("citizen can submit a report using a landmark without sharing GPS or coordinates", async ({ page }) => {
  let created: Record<string, unknown> | undefined;
  let reports: Record<string, unknown>[] = [];
  await page.route("http://localhost:8000/api/v1/**", async route => {
    const path = new URL(route.request().url()).pathname;
    const method = route.request().method();
    if (path === "/api/v1/locations/states") return route.fulfill({ json: states });
    if (path === "/api/v1/locations/states/LA/lgas") return route.fulfill({ json: lgas });
    if (path === "/api/v1/preferences") return route.fulfill({ json: {
      email_notifications: true, in_app_notifications: true, sms_notifications: false,
      sms_consent_at: null, sms_consent_revoked_at: null, phone_number: null,
      phone_verified_at: null, preferred_language: "en", updated_at: "2026-11-24T12:00:00Z",
    } });
    if (path === "/api/v1/auth/login") {
      return route.fulfill({ json: { access_token: "e2e-test-token", token_type: "bearer", user: citizen } });
    }
    if (path === "/api/v1/reports" && method === "GET") return route.fulfill({ json: reports });
    if (path === "/api/v1/reports" && method === "POST") {
      created = route.request().postDataJSON() as Record<string, unknown>;
      const report = {
        id: 702, ...created, latitude: null, longitude: null, gps_latitude: null, gps_longitude: null,
        status: "SUBMITTED", sla_due_at: null, resolved_at: null,
        created_at: "2026-11-24T12:00:00Z", updated_at: "2026-11-24T12:00:00Z",
      };
      reports = [report];
      return route.fulfill({ status: 201, json: report });
    }
    return route.fulfill({ status: 200, json: [] });
  });

  await page.goto("/login");
  await page.getByLabel("Email address").fill("citizen@example.test");
  await page.getByLabel("Password").fill("StrongTestPassword123");
  await page.getByRole("button", { name: /Sign in to GovConnect/ }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
  await page.getByRole("button", { name: /Submit a report/ }).click();
  await page.getByLabel("Report title").fill("Flooding beside the health centre");
  await page.getByLabel("Description").fill("Water covers the pedestrian entrance after heavy rain.");
  await page.getByLabel("Category").selectOption("Environment");
  await page.getByLabel("Incident state or FCT").selectOption("LA");
  await page.getByLabel("Incident LGA").selectOption("IKE");
  await page.getByLabel("Street, landmark, nearby building or address").fill("Beside Ikeja community health centre, Alausa");
  await page.getByRole("button", { name: "Submit report" }).click();

  await expect(page.getByText("Beside Ikeja community health centre, Alausa")).toBeVisible();
  expect(created).toMatchObject({
    title: "Flooding beside the health centre",
    address: "Beside Ikeja community health centre, Alausa",
    incident_state_code: "LA", incident_lga_code: "IKE",
  });
  expect(created).not.toHaveProperty("latitude");
  expect(created).not.toHaveProperty("longitude");
  expect(created).not.toHaveProperty("gps_latitude");
  expect(created).not.toHaveProperty("gps_longitude");
});

test("citizen can enter an LGA chat and join before posting", async ({ page }) => {
  let joined = false;
  let postedBody = "";
  await page.route("http://localhost:8000/api/v1/**", async route => {
    const path = new URL(route.request().url()).pathname;
    const method = route.request().method();
    if (path === "/api/v1/locations/states") return route.fulfill({ json: states });
    if (path === "/api/v1/locations/states/LA/lgas") return route.fulfill({ json: lgas });
    if (path === "/api/v1/preferences") return route.fulfill({ json: {
      email_notifications: true, in_app_notifications: true, sms_notifications: false,
      sms_consent_at: null, sms_consent_revoked_at: null, phone_number: null,
      phone_verified_at: null, preferred_language: "en", updated_at: "2026-11-24T12:00:00Z",
    } });
    if (path === "/api/v1/auth/login") {
      return route.fulfill({ json: { access_token: "e2e-test-token", token_type: "bearer", user: citizen } });
    }
    if (path === "/api/v1/community-spaces/lgas/IKE/chat/membership" && method === "GET") {
      return route.fulfill({ json: { room_code: "LGA-IKE", lga_code: "IKE", lga_name: "Ikeja", is_member: joined, joined_at: joined ? "2026-11-24T12:00:00Z" : null } });
    }
    if (path === "/api/v1/community-spaces/lgas/IKE/chat/membership" && method === "POST") {
      joined = true;
      return route.fulfill({ json: { room_code: "LGA-IKE", lga_code: "IKE", lga_name: "Ikeja", is_member: true, joined_at: "2026-11-24T12:00:00Z" } });
    }
    if (path === "/api/v1/community-spaces/lgas/IKE/chat/messages" && method === "GET") return route.fulfill({ json: [] });
    if (path === "/api/v1/community-spaces/lgas/IKE/chat/messages" && method === "POST") {
      postedBody = route.request().postDataJSON().body;
      return route.fulfill({ json: { id: 1, community_code: "LGA-IKE", author_user_id: citizen.id, author: citizen, body: postedBody, created_at: "2026-11-24T12:00:00Z" }, status: 201 });
    }
    return route.fulfill({ status: 200, json: [] });
  });

  await page.goto("/login");
  await page.getByLabel("Email address").fill("citizen@example.test");
  await page.getByLabel("Password").fill("StrongTestPassword123");
  await page.getByRole("button", { name: /Sign in to GovConnect/ }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
  await page.getByRole("link", { name: "Community Connect" }).click();
  await page.getByLabel("Choose a state").selectOption("LA");
  await expect(page.getByRole("button", { name: /Ikeja.*Optional live chat/ })).toBeVisible();
  await page.getByRole("button", { name: /Ikeja.*Optional live chat/ }).click();
  await expect(page).toHaveURL(/\/community-chat\/LGA-IKE$/);
  await page.getByRole("button", { name: "Join LGA chat" }).click();
  await expect(page.getByLabel("Write a message or photo caption")).toBeVisible();
  await page.getByLabel("Write a message or photo caption").fill("Road damage near the market.");
  await page.getByRole("button", { name: "Send message" }).click();
  await expect(page.getByText("Road damage near the market.")).toBeVisible();
  expect(joined).toBe(true);
  expect(postedBody).toBe("Road damage near the market.");
});


test("mobile signed-in navigation is horizontally reachable and keeps touch targets usable", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.route("http://localhost:8000/api/v1/**", async route => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/v1/auth/login") {
      return route.fulfill({ json: { access_token: "e2e-test-token", token_type: "bearer", user: citizen } });
    }
    if (path === "/api/v1/preferences") {
      return route.fulfill({ json: {
        email_notifications: true, in_app_notifications: true, sms_notifications: false,
        sms_consent_at: null, sms_consent_revoked_at: null, phone_number: null,
        phone_verified_at: null, preferred_language: "en", updated_at: "2026-11-30T12:00:00Z",
      } });
    }
    if (path.includes("unread-count")) return route.fulfill({ json: { unread_count: 0 } });
    if (path === "/api/v1/reports") return route.fulfill({ json: [] });
    return route.fulfill({ status: 200, json: [] });
  });

  await page.goto("/login");
  await page.getByLabel("Email address").fill("citizen@example.test");
  await page.getByLabel("Password").fill("StrongTestPassword123");
  await page.getByRole("button", { name: /Sign in to GovConnect/ }).click();
  await expect(page).toHaveURL(/\\/dashboard$/);

  const navigation = page.locator(".topbar-user");
  await expect(navigation).toBeVisible();
  await expect(page.getByRole("link", { name: "Preferences" })).toBeVisible();
  const navigationMetrics = await navigation.evaluate(element => {
    const style = getComputedStyle(element);
    return {
      width: element.getBoundingClientRect().width,
      viewport: document.documentElement.clientWidth,
      overflowX: style.overflowX,
      scrollWidth: element.scrollWidth,
      clientWidth: element.clientWidth,
    };
  });
  expect(navigationMetrics.width).toBeLessThanOrEqual(navigationMetrics.viewport);
  expect(navigationMetrics.overflowX).toBe("auto");
  expect(navigationMetrics.scrollWidth).toBeGreaterThanOrEqual(navigationMetrics.clientWidth);

  const navTargetHeight = await page.locator(".topbar-user .admin-nav-link").first().evaluate(element => element.getBoundingClientRect().height);
  expect(navTargetHeight).toBeGreaterThanOrEqual(44);

  const skipLink = page.locator(".skip-link");
  await skipLink.focus();
  await expect(skipLink).toBeFocused();
});
