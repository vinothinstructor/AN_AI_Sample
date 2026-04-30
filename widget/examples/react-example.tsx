/**
 * React host example — embed ai-analytics-chat in a React app.
 * The widget is a standard Web Component; no special wrappers needed.
 */
import React, { useEffect, useRef } from 'react';

// Tell TypeScript about the custom element JSX intrinsic
declare module 'react' {
  namespace JSX {
    interface IntrinsicElements {
      'ai-analytics-chat': React.DetailedHTMLProps<
        React.HTMLAttributes<HTMLElement> & {
          'api-url': string;
          'auth-token': string;
          theme?: 'light' | 'dark' | 'auto';
          dismissible?: boolean;
          suggestions?: string;
          'welcome-message'?: string;
          placeholder?: string;
        },
        HTMLElement
      >;
    }
  }
}

interface AiChatProps {
  apiUrl: string;
  authToken: string;
  suggestions?: string[];
}

export function AiChatWidget({ apiUrl, authToken, suggestions = [] }: AiChatProps) {
  const ref = useRef<HTMLElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;

    const handleAuthExpired = () => {
      // Refresh your token here, then update the attribute:
      // el.setAttribute('auth-token', newToken);
      console.warn('Auth expired — refresh token and update auth-token attribute');
    };

    const handleQuerySent = (e: Event) => {
      const detail = (e as CustomEvent<{ prompt: string; conversation_id: string }>).detail;
      console.log('Query sent:', detail.prompt);
    };

    el.addEventListener('auth-expired', handleAuthExpired);
    el.addEventListener('query-sent', handleQuerySent);

    return () => {
      el.removeEventListener('auth-expired', handleAuthExpired);
      el.removeEventListener('query-sent', handleQuerySent);
    };
  }, []);

  return (
    <ai-analytics-chat
      ref={ref}
      api-url={apiUrl}
      auth-token={authToken}
      theme="auto"
      suggestions={JSON.stringify(suggestions)}
      style={{ width: '480px', height: '700px', borderRadius: '12px', boxShadow: '0 4px 24px rgba(0,0,0,0.12)' }}
    />
  );
}

// In your app entry point, load the widget bundle:
// <script src="https://cdn.yourco.com/ai-chat-widget/v1.0.0/ai-chat-widget.min.js"></script>
// Or if using a bundler: import 'ai-analytics-chat-widget';
