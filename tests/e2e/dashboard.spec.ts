import { test, expect } from '@playwright/test';

test.describe('Dashboard - Merchant Mode', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/login', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('login-email-input').fill('test@strapq.com');
    await page.getByTestId('login-password-input').fill('test123');
    await page.getByTestId('login-submit-btn').click();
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

test.describe('Role Switching', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/login', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('login-email-input').fill('test@strapq.com');
    await page.getByTestId('login-password-input').fill('test123');
    await page.getByTestId('login-submit-btn').click();
    await expect(page.getByTestId('dashboard-title')).toBeVisible();
  });

  test('switch from merchant to provider updates dashboard', async ({ page }) => {
    // Should start as merchant
    await expect(page.getByTestId('dashboard-title')).toHaveText('Merchant Dashboard');
    
    // Switch role
    await page.getByTestId('role-switcher').click();
    
    // Wait for dashboard to update
    await expect(page.getByTestId('dashboard-title')).toHaveText('Provider Dashboard');
  });

  test('provider dashboard shows provider stats', async ({ page }) => {
    // Switch to provider
    await page.getByTestId('role-switcher').click();
    await expect(page.getByTestId('dashboard-title')).toHaveText('Provider Dashboard');

    // Provider-specific stats
    await expect(page.getByTestId('stat-total-assets')).toBeVisible();
    await expect(page.getByTestId('stat-active-assets')).toBeVisible();
    await expect(page.getByTestId('stat-completed-jobs')).toBeVisible();
    await expect(page.getByTestId('stat-earnings')).toBeVisible();
    
    // Switch back
    await page.getByTestId('role-switcher').click();
  });

  test('provider mode shows Add Asset button', async ({ page }) => {
    await page.getByTestId('role-switcher').click();
    await expect(page.getByTestId('dashboard-title')).toHaveText('Provider Dashboard');
    await expect(page.getByTestId('add-asset-btn')).toBeVisible();
    
    // Switch back
    await page.getByTestId('role-switcher').click();
  });

  test('provider mode shows My Assets in navigation', async ({ page }) => {
    await page.getByTestId('role-switcher').click();
    await expect(page.getByTestId('nav-my-assets')).toBeVisible();
    
    // Switch back
    await page.getByTestId('role-switcher').click();
  });
});
