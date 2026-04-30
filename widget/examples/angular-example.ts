/**
 * Angular host example — embed ai-analytics-chat in an Angular app.
 * Add CUSTOM_ELEMENTS_SCHEMA to your NgModule (or standalone component)
 * so Angular doesn't error on unknown elements.
 */
import {
  Component,
  Input,
  OnInit,
  OnDestroy,
  ElementRef,
  ViewChild,
  CUSTOM_ELEMENTS_SCHEMA,
  NgModule,
} from '@angular/core';

@Component({
  selector: 'app-ai-chat',
  template: `
    <ai-analytics-chat
      #widgetEl
      [attr.api-url]="apiUrl"
      [attr.auth-token]="authToken"
      [attr.suggestions]="suggestionsJson"
      theme="auto"
    ></ai-analytics-chat>
  `,
  styles: [`
    ai-analytics-chat {
      display: block;
      width: 480px;
      height: 700px;
      border-radius: 12px;
      box-shadow: 0 4px 24px rgba(0,0,0,0.12);
    }
  `],
})
export class AiChatComponent implements OnInit, OnDestroy {
  @Input() apiUrl = '';
  @Input() authToken = '';
  @Input() suggestions: string[] = [];

  @ViewChild('widgetEl') widgetEl!: ElementRef<HTMLElement>;

  get suggestionsJson(): string {
    return JSON.stringify(this.suggestions);
  }

  ngOnInit(): void {
    // Load the widget bundle if not already loaded globally
    // import('ai-analytics-chat-widget');
  }

  ngAfterViewInit(): void {
    const el = this.widgetEl.nativeElement;
    el.addEventListener('auth-expired', this.handleAuthExpired);
    el.addEventListener('response-received', this.handleResponse as EventListener);
  }

  ngOnDestroy(): void {
    const el = this.widgetEl?.nativeElement;
    if (el) {
      el.removeEventListener('auth-expired', this.handleAuthExpired);
      el.removeEventListener('response-received', this.handleResponse as EventListener);
    }
  }

  private handleAuthExpired = () => {
    console.warn('Auth expired — refresh token');
    // this.widgetEl.nativeElement.setAttribute('auth-token', refreshedToken);
  };

  private handleResponse = (e: CustomEvent) => {
    console.log('Response received:', e.detail);
  };
}

// Add to your NgModule:
@NgModule({
  declarations: [AiChatComponent],
  exports: [AiChatComponent],
  schemas: [CUSTOM_ELEMENTS_SCHEMA],
})
export class AiChatModule {}
