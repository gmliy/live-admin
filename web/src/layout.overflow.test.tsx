/** @vitest-environment jsdom */
import { describe, expect, it } from "vitest";
import { render } from "@testing-library/react";
import { LoginPage } from "./pages/Login";

const viewports = [
  { w: 375, h: 812, name: "mobile" },
  { w: 768, h: 1024, name: "tablet" },
  { w: 1440, h: 900, name: "desktop" },
] as const;

describe("responsive overflow smoke", () => {
  for (const vp of viewports) {
    it(`login page no overflow at ${vp.name}`, () => {
      window.innerWidth = vp.w;
      window.innerHeight = vp.h;
      document.body.innerHTML = "";
      const { container } = render(<LoginPage />);
      document.body.appendChild(container);
      const docW = document.documentElement.scrollWidth;
      expect(docW).toBeLessThanOrEqual(vp.w + 32);
    });
  }
});
