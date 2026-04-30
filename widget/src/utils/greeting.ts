const GREETING_RE = new RegExp(
  '^(' + [
    'hi', 'hello', 'hey', 'howdy', 'hiya', 'helo', 'heya',
    'yo', 'sup', 'greetings',
    'good\\s+morning', 'good\\s+afternoon', 'good\\s+evening', 'good\\s+day',
    'morning', 'afternoon', 'evening',
    "what'?s\\s+up", 'wassup',
    'how\\s+are\\s+you', "how'?s\\s+it\\s+going", 'how\\s+r\\s+u', 'how\\s+do\\s+you\\s+do',
    'nice\\s+to\\s+meet\\s+you', 'pleased\\s+to\\s+meet\\s+you',
    'hi\\s+there', 'hello\\s+there', 'hey\\s+there',
    'thanks', 'thank\\s+you', 'thx', 'ty',
    'ok', 'okay', 'sure', 'cool', 'great', 'awesome', 'nice',
    'bye', 'goodbye', 'see\\s+you', 'later', 'cya',
    'test', 'testing', 'ping', 'hello\\s+world',
  ].join('|') + ')[\\s!?.]*$',
  'i',
);

export function isGreeting(prompt: string): boolean {
  return GREETING_RE.test(prompt.trim());
}

export const GREETING_RESPONSE =
  "Hi there! I'm Analytics AI — your assistant for exploring clinical trial data. " +
  "You can ask me about patient enrollment, treatment outcomes, adverse events, " +
  "study timelines, cohort comparisons, and more. What would you like to explore?";

export const OUT_OF_SCOPE_RESPONSE =
  "Analytics AI is purpose-built to answer questions about your clinical trial data. " +
  "I can help with things like patient demographics, treatment efficacy, adverse event summaries, " +
  "enrollment trends, and study metrics — but I'm not able to answer general knowledge questions. " +
  "Try asking something specific to your trial data.";
