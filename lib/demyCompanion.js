/** Warm companion lines — Demy holds the patient’s hand through each step. */

function firstName(userOrName) {
  if (!userOrName) return null;
  if (typeof userOrName === "string") {
    const n = userOrName.trim();
    return n ? n.split(/\s+/)[0] : null;
  }
  const n = String(userOrName?.name || "").trim();
  return n ? n.split(/\s+/)[0] : null;
}

export function demyConsentSpeech(user) {
  const name = firstName(user);
  return name
    ? `${name}, before we begin I want you to feel safe. I’ll keep these three promises in sight — then we can walk in together.`
    : "Before we begin I want you to feel safe. I’ll keep these three promises in sight — then we can walk in together.";
}

export function demyHomeSpeech({
  name,
  intakeUnderway,
  complete,
  activeTitle,
  lastSent,
  loading,
} = {}) {
  const who = name || "there";
  if (loading) return "One second — settling in beside you…";
  if (intakeUnderway && !complete) {
    return `Hi ${who}. I’m still here with you. Whenever you’re ready, we can pick up from where we left off.`;
  }
  if (complete) {
    return `Nice work, ${who}. That intake is with your clinician now. I’m proud of the steps you took.`;
  }
  if (lastSent) {
    return `${who}, glad you’re here. Your last check-in is below if you want a peek — or we can start fresh together.`;
  }
  return `${who}, I’m Demy. Small steps only. Say the word when you’d like to begin — I’ll be right here.`;
}

export function demyClinicianSpeech({ startingFresh } = {}) {
  return startingFresh
    ? "First, tell me who you’re seeing. I’ll make sure this intake reaches only them — then we’ll begin side by side."
    : "Who are you seeing today? Pick your clinician and I’ll keep this path just between you and them.";
}

export function demyOverviewSpeech({ complete, activeTitle, doneCount, moduleCount } = {}) {
  if (complete) {
    return "This is everything you shared, gathered gently in one place. Take a look whenever you like — I’m with you.";
  }
  if (activeTitle) {
    return `Here’s your path so far${
      moduleCount ? ` · ${doneCount || 0} of ${moduleCount} modules` : ""
    }. We’re currently on “${activeTitle}”. Expand any step to reread your words, or continue when you’re ready.`;
  }
  return "Here’s your path. Expand a module to see what you already shared — I’ll stay beside you.";
}

export function demySafetySpeech() {
  return "I’m right here with you. You don’t have to finish anything on this screen.";
}

export function demyDoneSpeech(name) {
  const who = firstName(name) || "friend";
  return `Thank you, ${who}. You did something brave. Your clinician has what they need — rest easy. I’ll be here if you come back.`;
}

export function demyDiscardSpeech() {
  return "It’s okay to set this aside. Nothing is wrong with stopping. When you’re ready again, I’ll meet you at the beginning.";
}
