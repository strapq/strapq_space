import { test, expect } from '@playwright/test';

test.describe('Orders Flow', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/login', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('login-email-input').fill('test@strapq.com');
    await page.getByTestId('login-password-input').fill('test123');
    await page.getByTestId('login-submit-btn').click();
    await expect(page.getByTestId('dashboard-title')).toBeVisible();
  });

  test('orders page loads and shows title', async ({ page }) => {
    await page.goto('/orders', { waitUntil: 'domcontentloaded' });
    await expect(page.getByTestId('orders-title')).toBeVisible();
    await expect(page.getByTestId('orders-title')).toHaveText('My Orders');
  });

  test('orders page has search and filter controls', async ({ page }) => {
    await page.goto('/orders', { waitUntil: 'domcontentloaded' });
    await expect(page.getByTestId('orders-search')).toBeVisible();
    await expect(page.getByTestId('filter-all')).toBeVisible();
    await expect(page.getByTestId('filter-pending')).toBeVisible();
    await expect(page.getByTestId('filter-in_transit')).toBeVisible();
    await expect(page.getByTestId('filter-delivered')).toBeVisible();
  });

  test('new order page loads correctly', async ({ page }) => {
    await page.goto('/orders/new', { waitUntil: 'domcontentloaded' });
    await expect(page.getByTestId('new-order-title')).toBeVisible();
    await expect(page.getByTestId('new-order-title')).toHaveText('Create New Order');
    await expect(page.getByTestId('pickup-city')).toBeVisible();
    await expect(page.getByTestId('find-matches-btn')).toBeVisible();
  });

  test('new order - item name input is visible', async ({ page }) => {
    await page.goto('/orders/new', { waitUntil: 'domcontentloaded' });
    await expect(page.getByTestId('item-name-0')).toBeVisible();
    await expect(page.getByTestId('add-item-btn')).toBeVisible();
  });

  test('new order - add item button adds another item row', async ({ page }) => {
    await page.goto('/orders/new', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('add-item-btn').click();
    await expect(page.getByTestId('item-name-1')).toBeVisible();
  });

  test('new order - find matches requires pickup city', async ({ page }) => {
    await page.goto('/orders/new', { waitUntil: 'domcontentloaded' });
    // Fill item name but not pickup city
    await page.getByTestId('item-name-0').fill('Rice');
    await page.getByTestId('find-matches-btn').click();
    // Should stay on step 1 (pickup city required)
    await expect(page.getByTestId('find-matches-btn')).toBeVisible();
  });

  test('new order - complete order creation flow', async ({ page }) => {
    await page.goto('/orders/new', { waitUntil: 'domcontentloaded' });

    // Fill item details
    await page.getByTestId('item-name-0').fill('Test Goods');
    
    // Fill pickup location
    await page.getByTestId('pickup-city').fill('Lagos');
    
    // Fill delivery city  
    await page.getByTestId('delivery-city').fill('Abuja');

    // Find matches
    await page.getByTestId('find-matches-btn').click();

    // Step 2: Matches screen should load
    await expect(page.locator('h2').filter({ hasText: 'Available Matches' })).toBeVisible();

    // If matches exist, select first and proceed
    const matchCards = page.getByTestId('match-card-0');
    const matchExists = await matchCards.isVisible().catch(() => false);
    
    if (matchExists) {
      await matchCards.click();
      await expect(page.getByTestId('continue-to-confirm-btn')).toBeEnabled();
      await page.getByTestId('continue-to-confirm-btn').click();
      
      // Step 3: Confirm screen
      await expect(page.getByTestId('confirm-order-btn')).toBeVisible();
      await page.getByTestId('confirm-order-btn').click();
      
      // Should navigate to orders page
      await expect(page).toHaveURL(/\/orders/);
    } else {
      // No matches - "Edit Order" button should be visible
      await expect(page.getByRole('button', { name: 'Edit Order' })).toBeVisible();
    }
  });

  test('orders page shows new order button for merchant', async ({ page }) => {
    await page.goto('/orders', { waitUntil: 'domcontentloaded' });
    await expect(page.getByTestId('new-order-btn')).toBeVisible();
  });
});
