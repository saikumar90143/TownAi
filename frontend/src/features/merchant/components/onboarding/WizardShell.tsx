"use client";

import type { ReactNode } from "react";
import { Check } from "lucide-react";

export const WIZARD_STEPS = [
  { step: 1, title: "Business Identity", short: "Identity" },
  { step: 2, title: "Business Location", short: "Location" },
  { step: 3, title: "Search Discoverability", short: "Discoverability" },
  { step: 4, title: "Business Presence", short: "Presence" },
] as const;

interface WizardShellProps {
  currentStep: number;
  maxReachedStep: number;
  draftName?: string;
  completenessScore?: number;
  onSelectStep: (step: number) => void;
  children: ReactNode;
}

export function WizardShell({
  currentStep,
  maxReachedStep,
  draftName,
  completenessScore,
  onSelectStep,
  children,
}: WizardShellProps) {
  return (
    <div className="mx-auto max-w-4xl px-4 py-8">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-teal-700">
            TownPulse Business Registration
          </p>
          <h1 className="mt-1 text-2xl font-bold text-slate-900">
            {draftName ? `Continue Registration: ${draftName}` : "Register Your Business"}
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Complete all 4 steps to submit your business for moderator verification. Your progress
            is saved automatically after every step.
          </p>
        </div>
        {typeof completenessScore === "number" && (
          <div className="rounded-lg border border-teal-200 bg-teal-50 px-3 py-1.5 text-xs font-semibold text-teal-800">
            Profile Completeness: {completenessScore}%
          </div>
        )}
      </div>

      {/* 4-Step Progress Indicator */}
      <nav aria-label="Onboarding steps" className="mb-6">
        <ol className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {WIZARD_STEPS.map(({ step, title, short }) => {
            const isCurrent = step === currentStep;
            const isDone = step < currentStep;
            const canClick = step <= maxReachedStep;
            return (
              <li key={step}>
                <button
                  type="button"
                  disabled={!canClick}
                  onClick={() => canClick && onSelectStep(step)}
                  className={`flex w-full items-center gap-2.5 rounded-xl border px-3 py-2.5 text-left transition ${
                    isCurrent
                      ? "border-teal-600 bg-teal-50 text-teal-900 shadow-sm"
                      : isDone
                        ? "border-emerald-200 bg-emerald-50/70 text-emerald-900 hover:bg-emerald-50"
                        : canClick
                          ? "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                          : "cursor-not-allowed border-slate-200 bg-slate-50 text-slate-400"
                  }`}
                >
                  <span
                    className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold ${
                      isCurrent
                        ? "bg-teal-600 text-white"
                        : isDone
                          ? "bg-emerald-600 text-white"
                          : "bg-slate-200 text-slate-600"
                    }`}
                  >
                    {isDone ? <Check className="h-3.5 w-3.5" /> : step}
                  </span>
                  <div className="min-w-0">
                    <div className="truncate text-xs font-semibold sm:hidden">{short}</div>
                    <div className="hidden truncate text-xs font-semibold sm:block">{title}</div>
                  </div>
                </button>
              </li>
            );
          })}
        </ol>
      </nav>

      {children}
    </div>
  );
}
