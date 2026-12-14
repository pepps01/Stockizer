"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { useAuth } from "@/lib/auth-context";
import type { PlanFeature } from "@/lib/types";
import { PageShell, Skeleton } from "@/components/ui/primitives";

/**
 * Renders children with a guaranteed token, or a sign-in prompt. With `plan`,
 * the signed-in account must also have that part of the Investor plan
 * (the server enforces the same rule).
 */
export function RequireAuth({ children, feature, plan }: { children: (token: string) => ReactNode; feature: string; plan?: PlanFeature }) {
  const { token, user, isLoading } = useAuth();
  if (isLoading) {
    return (
      <PageShell>
        <Skeleton className="h-40" />
      </PageShell>
    );
  }
  if (!token) {
    return (
      <PageShell width="max-w-lg">
        <div className="card p-8 text-center">
          <h1 className="text-xl font-semibold">Sign in to use the {feature}</h1>
          <p className="mt-2 text-sm text-muted-foreground">Runs, parameters and signals are saved to your account.</p>
          <div className="mt-6 flex justify-center gap-3">
            <Link href="/login" className="btn-primary">
              Log in
            </Link>
            <Link href="/register" className="btn-secondary">
              Create account
            </Link>
          </div>
        </div>
      </PageShell>
    );
  }
  if (plan && user && user.features?.[plan] === false) {
    return <InvestorPlanRequired feature={feature} />;
  }
  return <>{children(token)}</>;
}

/** Shown to Free accounts on the Optimizer and Adviser. */
function InvestorPlanRequired({ feature }: { feature: string }) {
  return (
    <PageShell width="max-w-lg">
      <div className="card p-8 text-center">
        <span className="label-caps">Investor plan</span>
        <h1 className="mt-2 text-xl font-semibold">The {feature} is part of the Investor plan</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          The Optimizer tunes a strategy for each stock and the Adviser watches it for buy, hold and sell calls. Your account is on the
          Free plan, which includes the markets and the Selector. An administrator can switch your account to the Investor plan.
        </p>
        <div className="mt-6 flex justify-center gap-3">
          <Link href="/selector" className="btn-primary">
            Use the Selector
          </Link>
          <Link href="/markets" className="btn-secondary">
            Browse markets
          </Link>
        </div>
      </div>
    </PageShell>
  );
}
