import { useLayoutEffect } from "react";
import { useLocation, useNavigationType } from "react-router";

/** A new page starts at the top (F-5); back and forward keep the browser's own position. */
export default function ScrollToTop() {
  const { pathname, hash } = useLocation();
  const type = useNavigationType();
  useLayoutEffect(() => {
    if (type !== "POP" && !hash) window.scrollTo(0, 0);
  }, [pathname, hash, type]);
  return null;
}
