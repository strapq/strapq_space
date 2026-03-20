import { test, expect } from '@playwright/test';

const BASE = 'https://fluid-fulfillment.preview.emergentagent.com';

test.describe('Auth Flows', () => {
  test('login page loads correctly', async ({ page }) => {
    await page.goto('/login', { waitUntil: 'domcontentloaded' });
    await expect(page.getByTestId('login-email-input')).toBeVisible();
    await expect(page.getByTestId('login-password-input')).toBeVisible();
    await expect(page.getByTestId('login-submit-btn')).toBeVisible();
    await expect(page.getByTestId('login-register-link')).toBeVisible();
  });

  test('login with valid credentials navigates to dashboard', async ({ page }) => {
    await page.goto('/login', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('login-email-input').fill('test@strapq.com');
    await page.getByTestId('login-password-input').fill('test123');
    await page.getByTestId('login-submit-btn').click();
    await expect(page.getByTestId('dashboard-title')).toBeVisible();
    await expect(page.getByTestId('dashboard-title')).toHaveText('Merchant Dashboard');
  });

  test('login with invalid credentials shows error', async ({ page }) => {
    await page.goto('/login', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('login-email-input').fill('wrong@test.com');
    await page.getByTestId('login-password-input').fill('wrongpass');
    await page.getByTestId('login-submit-btn').click();
    // Should stay on login page
    await expect(page.getByTestId('login-submit-btn')).toBeVisible();
  });

  test('register page loads correctly', async ({ page }) => {
    await page.goto('/register', { waitUntil: 'domcontentloaded' });
    await expect(page.getByTestId('register-name-input')).toBeVisible();
    await expect(page.getByTestId('register-email-input')).toBeVisible();
    await expect(page.getByTestId('register-phone-input')).toBeVisible();
    await expect(page.getByTestId('register-password-input')).toBeVisible();
    await expect(page.getByTestId('register-submit-btn')).toBeVisible();
  });

  test('register new user and land on dashboard', async ({ page }) => {
    const ts = Date.now();
    await page.goto('/register', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('register-name-input').fill(`Test User ${ts}`);
    await page.getByTestId('register-email-input').fill(`newuser_${ts}@strapq.com`);
    await page.getByTestId('register-phone-input').fill('08012345678');
    await page.getByTestId('register-password-input').fill('testpass123');
    await page.getByTestId('register-confirm-password-input').fill('testpass123');
    await page.getByTestId('register-submit-btn').click();
    await expect(page.getByTestId('dashboard-title')).toBeVisible();
  });

  test('register link navigates to register page', async ({ page }) => {
    await page.goto('/login', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('login-register-link').click();
    await expect(page).toHaveURL(/\/register/);
  });

  test('logout clears session and redirects', async ({ page }) => {
    // Login first
    await page.goto('/login', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('login-email-input').fill('test@strapq.com');
    await page.getByTestId('login-password-input').fill('test123');
    await page.getByTestId('login-submit-btn').click();
    await expect(page.getByTestId('dashboard-title')).toBeVisible();

    // Logout
    await page.getByTestId('logout-btn').click();
    // Should redirect to landing or login
    await expect(page).toHaveURL(/\//);
    // Protected dashboard should no longer be accessible
    await page.goto('/dashboard', { waitUntil: 'domcontentloaded' });
    await expect(page).toHaveURL(/\/login/);
  });
});
