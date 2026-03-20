import { Page, expect } from '@playwright/test';

const API = 'https://fluid-fulfillment.preview.emergentagent.com/api';

export async function waitForAppReady(page: Page) {
  await page.waitForLoadState('domcontentloaded');
}

export async function dismissToasts(page: Page) {
  await page.addLocatorHandler(
    page.locator('[data-sonner-toast], .Toastify__toast, [role="status"].toast, .MuiSnackbar-root'),
    async () => {
      const close = page.locator('[data-sonner-toast] [data-close], [data-sonner-toast] button[aria-label="Close"], .Toastify__close-button, .MuiSnackbar-root button');
      await close.first().click({ timeout: 2000 }).catch(() => {});
    },
    { times: 10, noWaitAfter: true }
  );
}

export async function loginUser(page: Page, email = 'test@strapq.com', password = 'test123') {
  await page.goto('/login', { waitUntil: 'domcontentloaded' });
  await page.getByTestId('email-input').fill(email);
  await page.getByTestId('password-input').fill(password);
  await page.getByTestId('login-btn').click();
  await expect(page.getByTestId('dashboard-title')).toBeVisible();
}

export async function registerTestUser(page: Page) {
  const ts = Date.now();
  const email = `testuser_${ts}@strapq.com`;
  await page.goto('/register', { waitUntil: 'domcontentloaded' });
  await page.getByTestId('fullname-input').fill(`Test User ${ts}`);
  await page.getByTestId('email-input').fill(email);
  await page.getByTestId('phone-input').fill('08012345678');
  await page.getByTestId('password-input').fill('testpass123');
  await page.getByTestId('register-btn').click();
  await expect(page.getByTestId('dashboard-title')).toBeVisible();
  return email;
}

export async function checkForErrors(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const errorElements = Array.from(
      document.querySelectorAll('.error, [class*="error"], [id*="error"]')
    );
    return errorElements.map(el => el.textContent || '').filter(Boolean);
  });
}
