import { expect, test, type Page } from "@playwright/test";

const states = [{ code: "LA", name: "Lagos", geopolitical_zone: "South West" }];
const lgas = [{ code: "IKE", name: "Ikeja", state_code: "LA" }];

async function mockLocationDirectory(page: Page) {
  await page.route("http://localhost:8000/api/v1/**", async route => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/v1/locations/states") {
      return route.fulfill({ json: states });
    }
    if (path === "/api/v1/locations/states/LA/lgas") {
      return route.fulfill({ json: lgas });
    }
    if (path === "/api/v1/auth/login") {
      return route.fulfill({
        status: 401,
        json: { detail: "Invalid email or password" },
      });
    }
    return route.fulfill({ status: 200, json: [] });
  });
}

test("login controls are keyboard reachable and reflow at a 200-percent-width equivalent", async ({ page }) => {
  // A 640 CSS-pixel viewport approximates the available width at 200% zoom on a 1280px display.
  await page.setViewportSize({ width: 640, height: 900 });
  await mockLocationDirectory(page);
  await page.goto("/login");

  const email = page.getByLabel("Email address");
  const password = page.getByLabel("Password");
  const state = page.getByLabel("State or FCT");
  const lga = page.getByLabel("Local Government Area");

  await email.focus();
  await expect(email).toBeFocused();

  await page.keyboard.press("Tab");
  await expect(password).toBeFocused();

  await page.keyboard.press("Tab");
  await expect(state).toBeFocused();

  await state.selectOption("LA");
  await expect(lga).toBeEnabled();
  await page.keyboard.press("Tab");
  await expect(lga).toBeFocused();

  const dimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    document: document.documentElement.scrollWidth,
    body: document.body.scrollWidth,
  }));
  expect(dimensions.document).toBeLessThanOrEqual(dimensions.viewport);
  expect(dimensions.body).toBeLessThanOrEqual(dimensions.viewport);
});

test("keyboard form submission announces authentication errors", async ({ page }) => {
  await mockLocationDirectory(page);
  await page.goto("/login");

  await page.getByLabel("Email address").fill("citizen@example.test");
  const password = page.getByLabel("Password");
  await password.fill("wrong-password");
  await password.focus();
  await page.keyboard.press("Enter");

  await expect(page.getByRole("alert")).toContainText("Invalid email or password");
});
