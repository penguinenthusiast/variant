import { act, render } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { describe, expect, it, vi } from "vitest";
import ScrollToTop from "./ScrollToTop";

describe("ScrollToTop (F-5)", () => {
  it("scrolls to the top when the path changes by a link", async () => {
    const spy = vi.spyOn(window, "scrollTo").mockImplementation(() => {});
    const router = createMemoryRouter([{ path: "*", element: <ScrollToTop /> }], { initialEntries: ["/"] });
    render(<RouterProvider router={router} />);
    spy.mockClear();
    await act(() => router.navigate("/cases/new"));
    expect(spy).toHaveBeenCalledWith(0, 0);
  });
});
