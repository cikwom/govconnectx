import { expect, test } from "@playwright/test";

const citizen = {
  id: 42,
  email: "session-citizen@example.test",
  full_name: "Session Test Citizen",
  role: "citizen",
  is_active: true,
  home_state_code: null,
  home_lga_code: null,
};

test("legacy persistent tokens migrate to this tab and are removed from local storage", async ({ page, context }) => {
  let authorization = "";
  await page.addInitScript(() => {
    localStorage.setItem("govconnectx_access_token", "legacy-session-token");
  });
  await page.route("http://localhost:8000/api/v1/**", async route => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/v1/auth/me") {
      authorization = route.request().headers()["authorization"] ?? "";
      return route.fulfill({ json: citizen });
    }
    return route.fulfill({ status: 200, json: [] });
  });

  await page.goto("/");
  await expect.poll(() => page.evaluate(() => sessionStorage.getItem("govconnectx_access_token"))).toBe("legacy-session-token");
  expect(await page.evaluate(() => localStorage.getItem("govconnectx_access_token"))).toBeNull();
  expect(authorization).toBe("Bearer legacy-session-token");

  const anotherTab = await context.newPage();
  await anotherTab.goto("/");
  expect(await anotherTab.evaluate(() => sessionStorage.getItem("govconnectx_access_token"))).toBeNull();
  expect(await anotherTab.evaluate(() => localStorage.getItem("govconnectx_access_token"))).toBeNull();
  await anotherTab.close();
});

test("new sign-ins store the bearer token in tab session storage only", async ({ page }) => {
  await page.route("http://localhost:8000/api/v1/**", async route => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/v1/locations/states") {
      return route.fulfill({ json: [{ code: "LA", name: "Lagos", geopolitical_zone: "South West" }] });
    }
    if (path === "/api/v1/auth/login") {
      return route.fulfill({ json: { access_token: "new-session-token", token_type: "bearer", user: citizen } });
    }
    return route.fulfill({ status: 200, json: [] });
  });

  await page.goto("/login");
  await page.getByLabel("Email address").fill(citizen.email);
  await page.getByLabel("Password").fill("Strong-Test-Password-42");
  await page.getByRole("button", { name: /Sign in to GovConnect/ }).click();
  await expect(page).toHaveURL(/\/dashboard$/);

  expect(await page.evaluate(() => sessionStorage.getItem("govconnectx_access_token"))).toBe("new-session-token");
  expect(await page.evaluate(() => localStorage.getItem("govconnectx_access_token"))).toBeNull();
});
