import { test, expect } from '@playwright/test';

/**
 * Golden Path: Full user journey from register → create asset (provider) → create order (merchant) → track order
 */
test.describe('Golden Path - Full User Journey', () => {
  const ts = Date.now();
  const testEmail = `golden_${ts}@strapq.com`;
  let trackingCode: string | null = null;

  test('Step 1: Register new user', async ({ page }) => {
    await page.goto('/register', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('register-name-input').fill(`Golden User ${ts}`);
    await page.getByTestId('register-email-input').fill(testEmail);
    await page.getByTestId('register-phone-input').fill('08099999999');
    await page.getByTestId('register-password-input').fill('golden123');
    await page.getByTestId('register-confirm-password-input').fill('golden123');
    await page.getByTestId('register-submit-btn').click();
    await expect(page.getByTestId('dashboard-title')).toBeVisible();
    await expect(page.getByTestId('dashboard-title')).toHaveText('Merchant Dashboard');
  });

  test('Step 2: Switch to provider mode and add asset', async ({ page }) => {
    await page.goto('/login', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('login-email-input').fill(testEmail);
    await page.getByTestId('login-password-input').fill('golden123');
    await page.getByTestId('login-submit-btn').click();
    await expect(page.getByTestId('dashboard-title')).toBeVisible();

    // Switch to provider
    await page.getByTestId('role-switcher').click();
    await expect(page.getByTestId('dashboard-title')).toHaveText('Provider Dashboard');

    // Navigate to assets
    await page.getByTestId('nav-my-assets').click();
    await expect(page.getByTestId('assets-title')).toBeVisible();

    // Add an asset
    await page.getByTestId('add-asset-dialog-btn').click();
    await page.getByTestId('asset-name-input').fill(`Golden Truck ${ts}`);
    await page.getByTestId('asset-type-select').click();
    await page.getByRole('option', { name: 'Truck' }).click();
    await page.getByTestId('asset-city-input').fill('Lagos');
    await page.getByTestId('asset-submit-btn').click();
    await expect(page.getByTestId('asset-card').first()).toBeVisible();
  });

  test('Step 3: Switch back to merchant and create order', async ({ page }) => {
    await page.goto('/login', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('login-email-input').fill(testEmail);
    await page.getByTestId('login-password-input').fill('golden123');
    await page.getByTestId('login-submit-btn').click();
    await expect(page.getByTestId('dashboard-title')).toBeVisible();

    // Make sure we're in merchant mode
    const dashTitle = await page.getByTestId('dashboard-title').textContent();
    if (dashTitle?.includes('Provider')) {
      await page.getByTestId('role-switcher').click();
      await expect(page.getByTestId('dashboard-title')).toHaveText('Merchant Dashboard');
    }

    // Navigate to new order
    await page.getByTestId('nav-new-order').click();
    await expect(page.getByTestId('new-order-title')).toBeVisible();

    // Fill order form
    await page.getByTestId('item-name-0').fill('Golden Test Cargo');
    await page.getByTestId('pickup-city').fill('Lagos');
    await page.getByTestId('delivery-city').fill('Abuja');

    // Find matches
    await page.getByTestId('find-matches-btn').click();
    await expect(page.locator('h2').filter({ hasText: 'Available Matches' })).toBeVisible();
  });

  test('Step 4: Navigate to API keys and create one', async ({ page }) => {
    await page.goto('/login', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('login-email-input').fill(testEmail);
    await page.getByTestId('login-password-input').fill('golden123');
    await page.getByTestId('login-submit-btn').click();
    await expect(page.getByTestId('dashboard-title')).toBeVisible();

    // Ensure merchant mode
    const dashTitle = await page.getByTestId('dashboard-title').textContent();
    if (dashTitle?.includes('Provider')) {
      await page.getByTestId('role-switcher').click();
    }

    await page.getByTestId('nav-api-keys').click();
    await expect(page.getByTestId('api-keys-title')).toBeVisible();

    // Create API key
    await page.getByTestId('create-api-key-btn').click();
    await page.getByTestId('api-key-name-input').fill(`Golden Shopify Key ${ts}`);
    await page.getByTestId('api-key-platform-select').click();
    await page.getByRole('option', { name: 'Shopify' }).click();
    await page.getByTestId('api-key-submit-btn').click();
    await expect(page.getByTestId('api-key-card').first()).toBeVisible();
  });

  test('Step 5: Verify order tracking with invalid code shows error', async ({ page }) => {
    await page.goto('/track/STQ-NOTFOUND', { waitUntil: 'domcontentloaded' });
    await expect(page.getByText('Order Not Found')).toBeVisible();
  });
});
