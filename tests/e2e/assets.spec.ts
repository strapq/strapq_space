import { test, expect } from '@playwright/test';

test.describe('Assets Page', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/login', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('login-email-input').fill('test@strapq.com');
    await page.getByTestId('login-password-input').fill('test123');
    await page.getByTestId('login-submit-btn').click();
    await expect(page.getByTestId('dashboard-title')).toBeVisible();
    // Switch to provider mode for asset management
    await page.getByTestId('role-switcher').click();
    await expect(page.getByTestId('dashboard-title')).toHaveText('Provider Dashboard');
    await page.goto('/assets', { waitUntil: 'domcontentloaded' });
    await expect(page.getByTestId('assets-title')).toBeVisible();
  });

  test.afterEach(async ({ page }) => {
    // Switch back to merchant mode
    await page.goto('/dashboard', { waitUntil: 'domcontentloaded' });
    const dashTitle = page.getByTestId('dashboard-title');
    const text = await dashTitle.textContent();
    if (text?.includes('Provider')) {
      await page.getByTestId('role-switcher').click();
    }
  });

  test('assets page title is visible', async ({ page }) => {
    await expect(page.getByTestId('assets-title')).toHaveText('My Assets');
  });

  test('add asset button opens dialog', async ({ page }) => {
    await page.getByTestId('add-asset-dialog-btn').click();
    await expect(page.getByTestId('asset-name-input')).toBeVisible();
    await expect(page.getByTestId('asset-type-select')).toBeVisible();
    await expect(page.getByTestId('asset-city-input')).toBeVisible();
    await expect(page.getByTestId('asset-submit-btn')).toBeVisible();
  });

  test('create a truck asset successfully', async ({ page }) => {
    const ts = Date.now();
    await page.getByTestId('add-asset-dialog-btn').click();
    
    await page.getByTestId('asset-name-input').fill(`TEST Truck ${ts}`);
    
    // Select asset type
    await page.getByTestId('asset-type-select').click();
    await page.getByRole('option', { name: 'Truck' }).click();
    
    await page.getByTestId('asset-city-input').fill('Lagos');
    await page.getByTestId('asset-submit-btn').click();
    
    // Verify asset appears in list
    await expect(page.getByTestId('asset-card').first()).toBeVisible();
  });

  test('create a warehouse asset successfully', async ({ page }) => {
    const ts = Date.now();
    await page.getByTestId('add-asset-dialog-btn').click();
    
    await page.getByTestId('asset-name-input').fill(`TEST Warehouse ${ts}`);
    
    // Select warehouse type
    await page.getByTestId('asset-type-select').click();
    await page.getByRole('option', { name: 'Warehouse' }).click();
    
    await page.getByTestId('asset-city-input').fill('Abuja');
    await page.getByTestId('asset-submit-btn').click();
    
    // Asset should be created
    await expect(page.getByTestId('asset-card').first()).toBeVisible();
  });

  test('asset validation - empty required fields', async ({ page }) => {
    await page.getByTestId('add-asset-dialog-btn').click();
    await page.getByTestId('asset-submit-btn').click();
    // Should not close dialog since validation failed
    await expect(page.getByTestId('asset-name-input')).toBeVisible();
  });
});
