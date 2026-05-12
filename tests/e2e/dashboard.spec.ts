import { test, expect } from '@playwright/test';

test.describe('Dashboard - Merchant Mode', () => {
  test.beforeEach(async ({ page }) => {
    // Register a fresh user for each test
    const ts = Date.now();
    await page.goto('/register', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('register-name-input').fill(`Test User ${ts}`);
    await page.getByTestId('register-email-input').fill(`dashboard_${ts}@strapq.com`);
    await page.getByTestId('register-phone-input').fill('08012345678');
    await page.getByTestId('register-password-input').fill('testpass123');
    await page.getByTestId('register-confirm-password-input').fill('testpass123');
    await page.getByTestId('register-submit-btn').click();
    await expect(page.getByTestId('dashboard-title')).toBeVisible();
  });

  test('merchant dashboard shows correct title and stats', async ({ page }) => {
    await expect(page.getByTestId('dashboard-title')).toHaveText('Merchant Dashboard');
    await expect(page.getByTestId('stat-total-orders')).toBeVisible();
    await expect(page.getByTestId('stat-pending')).toBeVisible();
    await expect(page.getByTestId('stat-in-transit')).toBeVisible();
    await expect(page.getByTestId('stat-spent')).toBeVisible();
  });

  test('merchant dashboard has New Order button', async ({ page }) => {
    await expect(page.getByTestId('new-order-btn')).toBeVisible();
    await page.getByTestId('new-order-btn').click();
    await expect(page).toHaveURL(/\/orders\/new/);
  });

  test('merchant dashboard has Find Transport button', async ({ page }) => {
    await expect(page.getByTestId('find-transport-btn')).toBeVisible();
    await page.getByTestId('find-transport-btn').click();
    await expect(page).toHaveURL(/\/orders\/new/);
  });

  test('merchant dashboard has Book Storage button', async ({ page }) => {
    await expect(page.getByTestId('book-storage-btn')).toBeVisible();
  });

  test('sidebar navigation items for merchant', async ({ page }) => {
    await expect(page.getByTestId('nav-dashboard')).toBeVisible();
    await expect(page.getByTestId('nav-orders')).toBeVisible();
    await expect(page.getByTestId('nav-new-order')).toBeVisible();
    await expect(page.getByTestId('nav-api-keys')).toBeVisible();
  });

  test('role switcher is visible in sidebar', async ({ page }) => {
    await expect(page.getByTestId('role-switcher')).toBeVisible();
    // Should show Merchant mode
    const roleSwitcher = page.getByTestId('role-switcher');
    await expect(roleSwitcher).toContainText('Merchant');
  });
});

// BUG: Role switching fails with 405 error - frontend uses PUT but backend expects POST with body
// This test is left failing to document the bug
test.describe('Role Switching - BUG', () => {
  test.beforeEach(async ({ page }) => {
    const ts = Date.now();
    await page.goto('/register', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('register-name-input').fill(`Test User ${ts}`);
    await page.getByTestId('register-email-input').fill(`roleswitch_${ts}@strapq.com`);
    await page.getByTestId('register-phone-input').fill('08012345678');
    await page.getByTestId('register-password-input').fill('testpass123');
    await page.getByTestId('register-confirm-password-input').fill('testpass123');
    await page.getByTestId('register-submit-btn').click();
    await expect(page.getByTestId('dashboard-title')).toBeVisible();
  });

  // This test documents the bug - role switching fails with 405 error
  // Frontend uses axios.put('/api/auth/switch-role') but backend expects POST with {"role": "provider"}
  test('switch from merchant to provider - FAILS DUE TO BUG', async ({ page }) => {
    await expect(page.getByTestId('dashboard-title')).toHaveText('Merchant Dashboard');
    
    // Click role switcher - this will fail with 405 error
    await page.getByTestId('role-switcher').click();
    
    // This assertion will fail because the role switch API call fails
    await expect(page.getByTestId('dashboard-title')).toHaveText('Provider Dashboard');
  });
});
