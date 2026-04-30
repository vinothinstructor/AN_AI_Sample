import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

test.describe('Accessibility', () => {
  test('empty state has no critical axe violations', async ({ page }) => {
    await page.goto('/demo.html');
    await page.waitForSelector('ai-analytics-chat');

    const results = await new AxeBuilder({ page })
      .include('ai-analytics-chat')
      .analyze();

    const criticalViolations = results.violations.filter(
      (v) => v.impact === 'critical' || v.impact === 'serious',
    );
    expect(criticalViolations).toHaveLength(0);
  });

  test('input bar is keyboard accessible', async ({ page }) => {
    await page.goto('/demo.html');
    await page.waitForSelector('ai-analytics-chat');

    const widget = page.locator('ai-analytics-chat');
    const textarea = widget.locator('ai-chat-input-bar textarea');
    await textarea.focus();
    await expect(textarea).toBeFocused();
    await page.keyboard.press('Tab');
  });

  test('send button has aria-label', async ({ page }) => {
    await page.goto('/demo.html');
    await page.waitForSelector('ai-analytics-chat');

    const widget = page.locator('ai-analytics-chat');
    const sendBtn = widget.locator('ai-chat-input-bar button.send-btn');
    await expect(sendBtn).toHaveAttribute('aria-label');
  });
});
