import Link from "next/link";
import { Button } from "@/components/ui/button";

export default function Home() {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-4 px-6 text-center">
      <h1 className="text-4xl font-semibold tracking-tight">AlgoTrader</h1>
      <p className="max-w-md text-balance text-muted-foreground">
        Build your own trading strategy without code. Backtest it, paper trade
        it, run it.
      </p>
      <Button asChild className="mt-2">
        <Link href="/login">Sign in</Link>
      </Button>
    </main>
  );
}
