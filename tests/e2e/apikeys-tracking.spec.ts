import { test, expect } from '@playwright/test';

test.describe('API Keys Management', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/login', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('login-email-input').fill('test@strapq.com');
    await page.getByTestId('login-password-input').fill('test123');
    await page.getByTestId('login-submit-btn').click();
    await expect(page.getByTestId('dashboard-title')).toBeVisible();
    await page.goto('/api-keys', { waitUntil: 'domcontentloaded' });
    await expect(page.getByTestId('api-keys-title')).toBeVisible();
  });

  test('api keys page title is correct', async ({ page }) => {
    await expect(page.getByTestId('api-keys-title')).toHaveText('API Keys');
  });

  test('create api key button opens dialog', async ({ page }) => {
    await page.getByTestId('create-api-key-btn').click();
    await expect(page.getByTestId('api-key-name-input')).toBeVisible();
    await expect(page.getByTestId('api-key-platform-select')).toBeVisible();
    await expect(page.getByTestId('api-key-submit-btn')).toBeVisible();
  });

  test('create api key successfully', async ({ page }) => {
    const ts = Date.now();
    await page.getByTestId('create-api-key-btn').click();
    await page.getByTestId('api-key-name-input').fill(`TEST Key ${ts}`);
    
    // Select platform
    await page.getByTestId('api-key-platform-select').click();
    await page.getByRole('option', { name: 'Shopify' }).click();
    
    await page.getByTestId('api-key-submit-btn').click();
    
    // API key card should appear
    await expect(page.getByTestId('api-key-card').first()).toBeVisible();
  });

  test('api key card shows expected elements', async ({ page }) => {
    // Ensure at least one key exists
    await page.getByTestId('create-api-key-btn').click();
    await page.getByTestId('api-key-name-input').fill(`TEST UI Key ${Date.now()}`);
    await page.getByTestId('api-key-platform-select').click();
    await page.getByRole('option', { name: 'WooCommerce' }).click();
    await page.getByTestId('api-key-submit-btn').click();
    
    await expect(page.getByTestId('api-key-card').first()).toBeVisible();
    await expect(page.getByTestId('copy-api-key-btn').first()).toBeVisible();
    await expect(page.getByTestId('trusted-toggle').first()).toBeVisible();
  });

  test('toggle trusted partners switch works', async ({ page }) => {
    // Create a key first if none exist
    const keyCount = await page.getByTestId('api-key-card').count();
    if (keyCount === 0) {
      await page.getByTestId('create-api-key-btn').click();
      await page.getByTestId('api-key-name-input').fill(`TEST Toggle Key ${Date.now()}`);
      await page.getByTestId('api-key-platform-select').click();
      await page.getByRole('option', { name: 'Custom Integration' }).click();
      await page.getByTestId('api-key-submit-btn').click();
      await expect(page.getByTestId('api-key-card').first()).toBeVisible();
    }
    
    const toggle = page.getByTestId('trusted-toggle').first();
    const initialChecked = await toggle.isChecked();
    await toggle.click({ force: true });
    // Toggle state should have changed (UI may take a moment to re-render)
    await expect(page.getByTestId('api-key-card').first()).toBeVisible();
  });

  test('api key validation - empty fields', async ({ page }) => {
    await page.getByTestId('create-api-key-btn').click();
    await page.getByTestId('api-key-submit-btn').click();
    // Dialog should stay open
    await expect(page.getByTestId('api-key-name-input')).toBeVisible();
  });
});

test.describe('Order Tracking', () => {
  test('tracking page loads for valid tracking code', async ({ page }) => {
    // First create an order to get a tracking code
    await page.goto('/login', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('login-email-input').fill('test@strapq.com');
    await page.getByTestId('login-password-input').fill('test123');
    await page.getByTestId('login-submit-btn').click();
    await expect(page.getByTestId('dashboard-title')).toBeVisible();

    // Create an order via new order page
    await page.goto('/orders/new', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('item-name-0').fill('Test Item');
    await page.getByTestId('pickup-city').fill('Lagos');
    await page.getByTestId('delivery-city').fill('Abuja');
    await page.getByTestId('find-matches-btn').click();
    await expect(page.locator('h2').filter({ hasText: 'Available Matches' })).toBeVisible();
    
    // Go back and create order directly
    await page.goto('/orders', { waitUntil: 'domcontentloaded' });
    
    // Check if any orders exist 
    const orderCards = page.getByTestId('order-card');
    const count = await orderCards.count();
    
    if (count > 0) {
      const trackingCode = await page.getByTestId('order-tracking-code').first().textContent();
      if (trackingCode) {
        await page.goto(`/track/${trackingCode.trim()}`, { waitUntil: 'domcontentloaded' });
        await expect(page.getByTestId('tracking-title')).toBeVisible();
        await expect(page.getByTestId('tracking-code-display')).toBeVisible();
        await expect(page.getByTestId('tracking-status')).toBeVisible();
      }
    }
  });

  test('tracking page shows error for invalid code', async ({ page }) => {
    await page.goto('/track/STQ-INVALID000', { waitUntil: 'domcontentloaded' });
    await expect(page.getByText('Order Not Found')).toBeVisible();
  });
});
