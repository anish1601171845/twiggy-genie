import { expect, type Page, test } from "@playwright/test";

const SHOTS = process.env.SCREENSHOT_DIR;
async function shot(page: Page, name: string) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png` });
}

async function signup(page: Page, shots = true) {
  const email = `e2e-${Date.now()}-${Math.floor(Math.random() * 1e6)}@example.com`;
  await page.goto("/");
  if (shots) await shot(page, "01-landing");
  await page.getByRole("link", { name: "Get started" }).click();
  await page.getByLabel("Name").fill("Asha");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("correct-horse-42");
  await page.getByRole("button", { name: "Sign up" }).click();
  await expect(page.getByRole("heading", { name: "Tell Genie about you" })).toBeVisible();
  await page.getByLabel("City").selectOption("Hyderabad");
  await page.getByLabel("Vegetarian", { exact: true }).check();
  await page.getByLabel("Peanut / groundnut").check();
  await page.getByLabel("Default budget (₹, final total)").fill("1000");
  if (shots) await shot(page, "02-onboarding");
  await page.getByRole("button", { name: "Start ordering" }).click();
  await expect(page.getByRole("heading", { name: "What are you craving?" })).toBeVisible();
}

test("signup, Genie multi-turn order with explicit approval, tracking and cancellation", async ({ page }) => {
  await signup(page);
  const input = page.getByLabel("Message Genie");
  await input.fill("Get me paneer biryani");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText("Reply **yes**").or(page.getByText(/Reply\s+yes/))).toBeVisible({ timeout: 30_000 });
  const cart = page.getByRole("complementary", { name: "Live cart" });
  await expect(cart.getByText("Paneer Biryani", { exact: false }).first()).toBeVisible();
  await expect(cart.getByText("awaiting your approval")).toBeVisible();

  await input.fill("Make it two");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(cart.getByLabel("quantity")).toHaveText("2", { timeout: 30_000 });
  // trace is visible and readable
  await page.getByRole("button", { name: /steps/ }).last().click();
  await expect(page.getByText("update_cart_item").last()).toBeVisible();
  await shot(page, "03-genie-preview");

  // nothing is ordered until the explicit approval button
  await cart.getByRole("button", { name: "Yes, place order" }).click();
  await expect(page.getByText(/Order placed/)).toBeVisible({ timeout: 30_000 });
  await shot(page, "04-genie-placed");

  await page.getByRole("link", { name: "Orders" }).first().click();
  await page.getByRole("link", { name: /Tiffin Express|Royal|Biryani|Paneer/ }).first().click();
  await expect(page.getByText("Live updates: live")).toBeVisible({ timeout: 20_000 });
  await shot(page, "05-tracking");
  await page.getByRole("button", { name: "Cancel order" }).click();
  await expect(page.getByRole("heading", { name: "Order cancelled" })).toBeVisible();
});

test("restaurant browsing, cart edits, preview and checkout", async ({ page }) => {
  await signup(page, false);
  await page.getByRole("link", { name: "Restaurants" }).first().click();
  await expect(page.getByRole("heading", { name: /Restaurants/ })).toBeVisible();
  await page.getByLabel("Search dishes").fill("dosa");
  await shot(page, "06-restaurants");
  await page.locator("a[href^='/restaurants/R']").first().click();
  await page.getByRole("button", { name: "Add" }).first().click();
  await page.getByRole("button", { name: /^Increase/ }).first().click();
  await expect(page.getByLabel("quantity").first()).toHaveText("2");
  await shot(page, "07-menu-cart");
  await page.getByRole("button", { name: "Review & checkout" }).click();
  await page.getByRole("button", { name: "Preview order" }).click();
  await expect(page.getByRole("region", { name: "Order confirmation" })).toBeVisible();
  await shot(page, "08-confirm");
  await page.getByRole("button", { name: /Place order for/ }).click();
  await expect(page.getByText(/Live updates/)).toBeVisible({ timeout: 20_000 });
});

test("mobile layout: chat, cart drawer and approval @mobile", async ({ page }) => {
  await signup(page, false);
  await page.getByLabel("Message Genie").fill("Get me paneer biryani");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByRole("button", { name: "Yes, place it" })).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Open cart" }).click();
  await expect(page.getByRole("complementary", { name: "Live cart" })).toBeVisible();
  await shot(page, "09-mobile-cart");
});
