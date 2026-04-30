import { test, expect } from '@playwright/test';

test.describe('Smoke tests', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/demo.html');
    await page.waitForSelector('ai-analytics-chat');
  });

  test('empty state is visible on load', async ({ page }) => {
    const widget = page.locator('ai-analytics-chat');
    await expect(widget).toBeVisible();

    const shadowHandle = await widget.evaluateHandle((el: HTMLElement) => el.shadowRoot);
    const emptyState = page.locator('ai-analytics-chat').locator('ai-chat-empty-state');
    await expect(emptyState).toBeVisible();
  });

  test('clicking a suggestion submits it and shows loading', async ({ page }) => {
    const widget = page.locator('ai-analytics-chat');
    const suggestionBtn = widget.locator('ai-chat-empty-state button.suggestion-btn').first();
    if (await suggestionBtn.isVisible()) {
      await suggestionBtn.click();
      await expect(widget.locator('ai-chat-loading-message')).toBeVisible();
    }
  });

  test('can type in input and send', async ({ page }) => {
    const widget = page.locator('ai-analytics-chat');
    const input = widget.locator('ai-chat-input-bar textarea');
    await input.fill('How many users registered last month?');
    await input.press('Enter');
    await expect(widget.locator('ai-chat-loading-message')).toBeVisible();
  });

  test('response renders after loading', async ({ page }) => {
    const widget = page.locator('ai-analytics-chat');
    const input = widget.locator('ai-chat-input-bar textarea');
    await input.fill('Total count of users');
    await input.press('Enter');
    await expect(widget.locator('ai-chat-data-message, ai-chat-text-message')).toBeVisible({ timeout: 10000 });
  });
});
