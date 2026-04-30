import { css } from 'lit';

export const aiMessageBaseStyles = css`
  :host {
    display: flex;
    flex-direction: column;
    animation: fadeInUp 0.25s ease both;
    max-width: 100%;
  }

  @keyframes fadeInUp {
    from { opacity: 0; transform: translateY(10px); }
    to   { opacity: 1; transform: translateY(0); }
  }

  .ai-row {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .label {
    font-size: 11px;
    font-weight: 700;
    color: var(--ai-chat-accent);
    text-transform: uppercase;
    letter-spacing: 0.06em;
  }

  .content {
    min-width: 0;
  }
`;
