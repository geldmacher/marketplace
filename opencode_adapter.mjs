import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { Plugin, Skill } from "@opencode/plugin";

const root = new URL("./", import.meta.url);
const manifest = JSON.parse(await readFile(new URL("package.json", root), "utf8"));

export default Plugin.define({
  id: manifest.name,

  async setup(ctx) {
    if (manifest.name === "geldmacher-security" && manifest.securityGuard === true) {
      const source = new URL("bundle/skills/security-guard-setup/references/security-guard.md", root);
      const text = await readFile(source, "utf8");
      await ctx.session.hook("context", (event) => {
        event.system.push({ type: "text", text });
      });
    }

    const inventory = JSON.parse(await readFile(new URL("inventory.json", root), "utf8"));
    const skills = await Promise.all(inventory.map(async ({ name, description, autoinvoke }) => {
      const source = new URL(`bundle/skills/${name}/SKILL.md`, root);
      const markdown = await readFile(source, "utf8");
      const header = /^---\r?\n[\s\S]*?\r?\n---\r?\n/.exec(markdown);
      return {
        id: Skill.ID.make(name),
        name: Skill.Name.make(name),
        description,
        path: Skill.Info.fields.path.make(fileURLToPath(source)),
        content: header ? markdown.slice(header[0].length).trim() : markdown.trim(),
        autoinvoke,
      };
    }));

    await ctx.skill.transform((editor) => {
      for (const skill of skills) editor.add(skill);
    });
    await ctx.command.transform((editor) => {
      for (const { name, description, command } of inventory) {
        if (!command) continue;
        editor.add({
          name,
          description,
          execute: async ({ sessionID, prompt, delivery }) => {
            await ctx.session.prompt({
              ...prompt,
              sessionID,
              text: `Load the \`${name}\` skill and apply it to the current request.\n\n${prompt.text ?? ""}`,
              delivery,
            });
          },
        });
      }
    });
  },
});
