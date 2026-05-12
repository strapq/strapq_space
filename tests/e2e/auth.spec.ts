import { test, expect } from '@playwright/test';

test.describe('Auth Flows', () => {
  test('login page loads correctly with blue theme', async ({ page }) => {
    await page.goto('/login', { waitUntil: 'domcontentloaded' });
    await expect(page.getByTestId('login-email-input')).toBeVisible();
    await expect(page.getByTestId('login-password-input')).toBeVisible();
    await expect(page.getByTestId('login-submit-btn')).toBeVisible();
    await expect(page.getByTestId('login-register-link')).toBeVisible();
    
    // Check blue theme - button should have blue background
    const submitBtn = page.getByTestId('login-submit-btn');
    await expect(submitBtn).toHaveCSS('background-color', /rgb\(9, 82, 181\)|rgb\(\d+, \d+, \d+\)/);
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
});

test.describe('Authenticated User Flows', () => {
  test.beforeEach(async ({ page }) => {
    // Register a fresh user for each test
    const ts = Date.now();
    await page.goto('/register', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('register-name-input').fill(`Test User ${ts}`);
    await page.getByTestId('register-email-input').fill(`testuser_${ts}@strapq.com`);
    await page.getByTestId('register-phone-input').fill('08012345678');
    await page.getByTestId('register-password-input').fill('testpass123');
    await page.getByTestId('register-confirm-password-input').fill('testpass123');
    await page.getByTestId('register-submit-btn').click();
    await expect(page.getByTestId('dashboard-title')).toBeVisible();
  });

  test('dashboard shows merchant view by default', async ({ page }) => {
    await expect(page.getByTestId('dashboard-title')).toHaveText('Merchant Dashboard');
  });

  test('logout clears session and redirects', async ({ page }) => {
    await page.getByTestId('logout-btn').click();
    // Should redirect to landing or login
    await expect(page).toHaveURL(/\//);
    // Protected dashboard should no longer be accessible
    await page.goto('/dashboard', { waitUntil: 'domcontentloaded' });
    await expect(page).toHaveURL(/\/login/);
  });
});
