import { expect, test } from "vitest";
import {
  filterSlashCommands,
  findSlashTrigger,
  matchSlashSubmit,
  SLASH_COMMANDS,
} from "./slashCommands";

test("exports all 24 legacy slash commands", () => {
  expect(SLASH_COMMANDS).toHaveLength(24);
  const names = SLASH_COMMANDS.map((c) => c.cmd);
  expect(names).toContain("leyes");
  expect(names).toContain("seguir");
  expect(names).toContain("tema");
  expect(names).toContain("nueva");
});

test("detects slash triggers only at start or after whitespace", () => {
  expect(findSlashTrigger("/ley")).toEqual({ start: 0, query: "ley" });
  expect(findSlashTrigger("buscar /imp")).toEqual({ start: 7, query: "imp" });
  expect(findSlashTrigger("https://impo.com.uy/bases")).toBeNull();
  expect(findSlashTrigger("/leyes algo")).toBeNull();
});

test("ranks exact prefix and alias matches accent-insensitively", () => {
  const byAlias = filterSlashCommands("bcu");
  expect(byAlias[0]?.item.cmd).toBe("economia");
  expect(byAlias[0]?.matchedAlias).toBe("bcu");

  const empty = filterSlashCommands("");
  expect(empty).toHaveLength(24);
});

test("matches direct slash submit including argument commands", () => {
  const seguir = matchSlashSubmit("/seguir OSE");
  expect(seguir?.cmd.cmd).toBe("seguir");
  expect(seguir?.rest).toBe("OSE");

  const leyes = matchSlashSubmit("/impo ley 18381");
  expect(leyes?.cmd.cmd).toBe("leyes");
  expect(leyes?.rest).toBe("ley 18381");

  expect(matchSlashSubmit("pregunta normal")).toBeNull();
});
