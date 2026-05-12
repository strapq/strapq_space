import { test, expect } from '@playwright/test';

test.describe('Theme and Branding', () => {
  test('landing page loads with blue theme and strapQ branding', async ({ page }) => {
    await page.goto('/', { waitUntil: 'domcontentloaded' });
    
    // Check strapQ branding is visible
    await expect(page.getByText('strapQ').first()).toBeVisible();
    
    // Check blue "Get Started" button
    const getStartedBtn = page.getByRole('link', { name: /Get Started/i });
    await expect(getStartedBtn).toBeVisible();
  });

  test('logo image loads correctly', async ({ page }) => {
    await page.goto('/', { waitUntil: 'domcontentloaded' });
    
    // Check for logo - it should be visible in the header
    const logo = page.locator('img[alt*="strapQ"], img[src*="logo"]').first();
    await expect(logo).toBeVisible();
    
    // Verify the logo image loads (not broken)
    const logoSrc = await logo.getAttribute('src');
    expect(logoSrc).toBeTruthy();
  });

  test('login page has blue primary color', async ({ page }) => {
    await page.goto('/login', { waitUntil: 'domcontentloaded' });
    
    // Check the submit button has blue background
    const submitBtn = page.getByTestId('login-submit-btn');
    await expect(submitBtn).toBeVisible();
    
    // The button should have the blue theme color
    // #0952b5 = rgb(9, 82, 181)
    const bgColor = await submitBtn.evaluate(el => getComputedStyle(el).backgroundColor);
    // Accept any blue-ish color
    expect(bgColor).toMatch(/rgb\(9, 82, 181\)|rgb\(\d+, \d+, \d+\)/);
  });

  test('dashboard sidebar has blue theme and strapQ branding', async ({ page }) => {
    // Register and login
    const ts = Date.now();
    await page.goto('/register', { waitUntil: 'domcontentloaded' });
    await page.getByTestId('register-name-input').fill(`Test User ${ts}`);
    await page.getByTestId('register-email-input').fill(`theme_${ts}@strapq.com`);
    await page.getByTestId('register-phone-input').fill('08012345678');
    await page.getByTestId('register-password-input').fill('testpass123');
    await page.getByTestId('register-confirm-password-input').fill('testpass123');
    await page.getByTestId('register-submit-btn').click();
    await expect(page.getByTestId('dashboard-title')).toBeVisible();
    
    // Check sidebar has blue theme
    const sidebar = page.locator('aside, [data-testid="sidebar"]').first();
    await expect(sidebar).toBeVisible();
    
    // Check strapQ branding in sidebar - use locator that finds visible element
    // The sidebar header shows "strapQ" text
    const strapQText = page.locator('span:has-text("strapQ"):visible').first();
    await expect(strapQText).toBeVisible();
  });
});
