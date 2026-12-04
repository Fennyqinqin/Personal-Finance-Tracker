import { useEffect, useState } from "react";
import { errMsg } from "./api";

/**
 * Load data when the component opens or when `deps` change.
 *   const { data, loading, error, reload } = useFetch(() => api.get("/x").then(r => r.data), [x]);
 */
export function useFetch(fn, deps = []) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    fn()
      .then((result) => {
        if (alive) {
          setData(result);
          setError(null);
        }
      })
      .catch((e) => alive && setError(errMsg(e)))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);

  return { data, loading, error, reload: () => setTick((t) => t + 1) };
}
