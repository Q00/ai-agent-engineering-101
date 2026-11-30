const fs = require("node:fs");
const { makeContract } = require("./contract.js");

async function main() {
  const input = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
  process.stdout.write(JSON.stringify(await makeContract(input), null, 2) + "\n");
}
main().catch(error => { console.error(error); process.exitCode = 1; });
