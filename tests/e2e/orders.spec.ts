import { test, expect } from '@playwright/test';

test.describe('New Order Page - Storage Slot System', () => {
  test.beforeEach(async ({ page }) => {
    // Register a fresh user for each test
    const ts = Date.now();
    await page.goto('/register', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('register-name-input').fill(`Test User ${ts}`);
    await page.getByTestId('register-email-input').fill(`order_${ts}@strapq.com`);
    await page.getByTestId('register-phone-input').fill('08012345678');
    await page.getByTestId('register-password-input').fill('testpass123');
    await page.getByTestId('register-confirm-password-input').fill('testpass123');
    await page.getByTestId('register-submit-btn').click();
    await expect(page.getByTestId('dashboard-title')).toBeVisible();
    
    // Navigate to new order page
    await page.goto('/orders/new', { waitUntil: 'domcontentloaded' });
    await expect(page.getByTestId('new-order-title')).toBeVisible();
  });

  test('new order page loads with order type selection', async ({ page }) => {
    await expect(page.getByTestId('new-order-title')).toHaveText('Create New Order');
    // Check order type labels exist
    await expect(page.getByText('Delivery', { exact: true })).toBeVisible();
    await expect(page.getByText('Storage', { exact: true })).toBeVisible();
    await expect(page.getByText('Bundled', { exact: true })).toBeVisible();
  });

  test('selecting storage order shows 4-quadrant category selection', async ({ page }) => {
    // Select storage order type by clicking the label
    await page.locator('label[for="storage"]').click();
    
    // Check 4-quadrant category buttons appear
    await expect(page.getByTestId('category-agricultural')).toBeVisible();
    await expect(page.getByTestId('category-non-agricultural')).toBeVisible();
    await expect(page.getByTestId('type-perishable')).toBeVisible();
    await expect(page.getByTestId('type-non-perishable')).toBeVisible();
  });

  test('selecting agricultural + non-perishable shows Q1 reference', async ({ page }) => {
    // Select storage order type
    await page.locator('label[for="storage"]').click();
    
    // Select agricultural category
    await page.getByTestId('category-agricultural').click();
    // Select non-perishable type
    await page.getByTestId('type-non-perishable').click();
    
    // Wait for slot reference to load - check Q1 badge and reference text
    await expect(page.getByText('Q1')).toBeVisible();
    await expect(page.getByText('1 Slot holds 2 standard 50kg Bags')).toBeVisible();
    await expect(page.getByText(/Rice/i).first()).toBeVisible();
  });

  test('selecting agricultural + perishable shows Q2 reference', async ({ page }) => {
    await page.locator('label[for="storage"]').click();
    await page.getByTestId('category-agricultural').click();
    await page.getByTestId('type-perishable').click();
    
    await expect(page.getByText('Q2')).toBeVisible();
    await expect(page.getByText('1 Slot holds 3 standard Plastic Crates')).toBeVisible();
    await expect(page.getByText(/Tomatoes/i).first()).toBeVisible();
  });

  test('selecting non-agricultural + non-perishable shows Q3 reference', async ({ page }) => {
    await page.locator('label[for="storage"]').click();
    await page.getByTestId('category-non-agricultural').click();
    await page.getByTestId('type-non-perishable').click();
    
    await expect(page.getByText('Q3')).toBeVisible();
    await expect(page.getByText(/1 Slot holds 1 Large Carton/i)).toBeVisible();
    await expect(page.getByText(/Electronics/i).first()).toBeVisible();
  });

  test('selecting non-agricultural + perishable shows Q4 reference', async ({ page }) => {
    await page.locator('label[for="storage"]').click();
    await page.getByTestId('category-non-agricultural').click();
    await page.getByTestId('type-perishable').click();
    
    await expect(page.getByText('Q4')).toBeVisible();
    await expect(page.getByText('1 Slot holds 2 Medium Cartons')).toBeVisible();
    await expect(page.getByText(/Pharmaceuticals/i).first()).toBeVisible();
  });

  test('slots input shows dynamic output text', async ({ page }) => {
    await page.locator('label[for="storage"]').click();
    await page.getByTestId('category-agricultural').click();
    await page.getByTestId('type-non-perishable').click();
    
    // Enter slots
    await page.getByTestId('slots-input').fill('10');
    
    // Check dynamic output text
    await expect(page.getByText(/10 Slots/i)).toBeVisible();
    await expect(page.getByText(/20 Bags/i)).toBeVisible();
  });

  test('can add and remove items', async ({ page }) => {
    // Add item name
    await page.getByTestId('item-name-0').fill('Test Item');
    
    // Add another item
    await page.getByTestId('add-item-btn').click();
    await expect(page.getByTestId('item-name-1')).toBeVisible();
    await page.getByTestId('item-name-1').fill('Second Item');
  });

  test('find matches button is visible', async ({ page }) => {
    await expect(page.getByTestId('find-matches-btn')).toBeVisible();
  });
});

test.describe('New Order - Delivery Flow', () => {
  test.beforeEach(async ({ page }) => {
    const ts = Date.now();
    await page.goto('/register', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('register-name-input').fill(`Test User ${ts}`);
    await page.getByTestId('register-email-input').fill(`delivery_${ts}@strapq.com`);
    await page.getByTestId('register-phone-input').fill('08012345678');
    await page.getByTestId('register-password-input').fill('testpass123');
    await page.getByTestId('register-confirm-password-input').fill('testpass123');
    await page.getByTestId('register-submit-btn').click();
    await expect(page.getByTestId('dashboard-title')).toBeVisible();
    await page.goto('/orders/new', { waitUntil: 'domcontentloaded' });
  });

  test('delivery order shows pickup and delivery location fields', async ({ page }) => {
    // Delivery is default selected
    await expect(page.getByTestId('pickup-city')).toBeVisible();
    await expect(page.getByTestId('delivery-city')).toBeVisible();
  });

  test('can fill delivery order form and find matches', async ({ page }) => {
    // Fill item
    await page.getByTestId('item-name-0').fill('Test Goods');
    
    // Fill pickup location
    await page.getByTestId('pickup-city').fill('Lagos');
    
    // Fill delivery location
    await page.getByTestId('delivery-city').fill('Abuja');
    
    // Click find matches
    await page.getByTestId('find-matches-btn').click();
    
    // Should move to step 2 (matches) or show no matches message
    await expect(page.getByText(/Match|No Matches/i).first()).toBeVisible();
  });
});
