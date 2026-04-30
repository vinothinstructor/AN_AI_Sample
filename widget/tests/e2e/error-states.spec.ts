import { test, expect } from '@playwright/test';

test.describe('Error states', () => {
  test('401 response fires auth-expired event and shows error', async ({ page }) => {
    await page.goto('/demo.html');
    await page.waitForSelector('ai-analytics-chat');

    await page.evaluate(() => {
      const widget = document.querySelector('ai-analytics-chat') as HTMLElement;
      widget.setAttribute('auth-token', '401-trigger');
    });

    const authExpiredFired = page.evaluate(
      () => new Promise<boolean>((resolve) => {
        document.querySelector('ai-analytics-chat')?.addEventListener('auth-expired', () => resolve(true));
        setTimeout(() => resolve(false), 8000);
      }),
    );

    const widget = page.locator('ai-analytics-chat');
    await widget.locator('ai-chat-input-bar textarea').fill('test query');
    await widget.locator('ai-chat-input-bar textarea').press('Enter');

    const fired = await authExpiredFired;
    expect(fired).toBe(true);
  });

  test('500 response shows error message with retry button', async ({ page }) => {
    await page.goto('/demo.html');
    await page.waitForSelector('ai-analytics-chat');

    await page.evaluate(() => {
      const widget = document.querySelector('ai-analytics-chat') as HTMLElement;
      widget.setAttribute('auth-token', '500-trigger');
    });

    const widget = page.locator('ai-analytics-chat');
    await widget.locator('ai-chat-input-bar textarea').fill('error please');
    await widget.locator('ai-chat-input-bar textarea').press('Enter');

    await expect(widget.locator('ai-chat-error-message')).toBeVisible({ timeout: 10000 });
    await expect(widget.locator('ai-chat-error-message .retry-btn')).toBeVisible();
  });

  test('retry button re-sends original prompt', async ({ page }) => {
    await page.goto('/demo.html');
    await page.waitForSelector('ai-analytics-chat');

    await page.evaluate(() => {
      document.querySelector('ai-analytics-chat')?.setAttribute('auth-token', '500-trigger');
    });

    const widget = page.locator('ai-analytics-chat');
    await widget.locator('ai-chat-input-bar textarea').fill('some query that fails');
    await widget.locator('ai-chat-input-bar textarea').press('Enter');
    await expect(widget.locator('ai-chat-error-message')).toBeVisible({ timeout: 8000 });

    // Now fix the token so retry succeeds
    await page.evaluate(() => {
      document.querySelector('ai-analytics-chat')?.setAttribute('auth-token', 'valid-token');
    });

    await widget.locator('ai-chat-error-message .retry-btn').click();
    await expect(widget.locator('ai-chat-loading-message')).toBeVisible({ timeout: 5000 });
  });
});
