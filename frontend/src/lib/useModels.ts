import { useEffect, useState } from "react";
import { fetchModels } from "./api";
import type { OpenRouterModel } from "../types/api";

let cached: Promise<OpenRouterModel[]> | null = null;

function loadModels(): Promise<OpenRouterModel[]> {
  if (!cached) {
    cached = fetchModels().catch((err) => {
      cached = null;
      throw err;
    });
  }
  return cached;
}

/** Fetch the OpenRouter catalog once per session; [] while loading/failing. */
export function useModels(): OpenRouterModel[] {
  const [models, setModels] = useState<OpenRouterModel[]>([]);
  useEffect(() => {
    let alive = true;
    loadModels()
      .then((m) => {
        if (alive) setModels(m);
      })
      .catch(() => {
        if (alive) setModels([]);
      });
    return () => {
      alive = false;
    };
  }, []);
  return models;
}
