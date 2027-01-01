const KEY = "rop-onboarding-v1";

export type OnboardingState = {
  step: 1 | 2 | 3;
  demoMode: boolean;
  keysConfigured: boolean;
  verifiedEvidenceCount: number;
  opportunityText: string;
  companyName: string;
  completed: boolean;
};

export const defaultOnboarding = (): OnboardingState => ({
  step: 1,
  demoMode: false,
  keysConfigured: false,
  verifiedEvidenceCount: 0,
  opportunityText: "",
  companyName: "",
  completed: false,
});

export function loadOnboarding(): OnboardingState {
  if (typeof window === "undefined") {
    return defaultOnboarding();
  }
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) {
      return defaultOnboarding();
    }
    return { ...defaultOnboarding(), ...JSON.parse(raw) } as OnboardingState;
  } catch {
    return defaultOnboarding();
  }
}

export function saveOnboarding(state: OnboardingState): void {
  localStorage.setItem(KEY, JSON.stringify(state));
}