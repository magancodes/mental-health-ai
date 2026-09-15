import { Suspense } from "react";
import AuthCallbackPage from "./callback-client";

export default function Page() {
  return (
    <Suspense
      fallback={
        <div className="min-h-[100dvh] grid place-items-center px-6">
          <p className="eyebrow">Signing you in</p>
        </div>
      }
    >
      <AuthCallbackPage />
    </Suspense>
  );
}
