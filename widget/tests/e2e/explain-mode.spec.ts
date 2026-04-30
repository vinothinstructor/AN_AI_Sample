import { test, expect } from '@playwright/test';

test.describe('Explain mode', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/demo-explain.html');
    await page.waitForSelector('ai-analytics-chat');
  });

  test('explain toggle is visible', async ({ page }) => {
    const toggle = page.locator('ai-analytics-chat ai-chat-header input[role="switch"]');
    await expect(toggle).toBeVisible();
  });

  test('toggling explain opens split view', async ({ page }) => {
    const toggle = page.locator('ai-analytics-chat ai-chat-header input[role="switch"]');
    await toggle.click();

    const explainPane = page.locator('ai-analytics-chat ai-explain-pane');
    await expect(explainPane).toBeVisible();
  });

  test('toggling explain off collapses split view', async ({ page }) => {
    const toggle = page.locator('ai-analytics-chat ai-chat-header input[role="switch"]');
    await toggle.click();
    await toggle.click();

    const explainPane = page.locator('ai-analytics-chat ai-explain-pane');
    await expect(explainPane).not.toBeVisible();
  });
});
