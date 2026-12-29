/* Test driver: read a JSON list of [function, ...args] on stdin and print the
   JSON list of results. */
const motion = require("./figure_motion.js");
let input = "";
process.stdin.on("data", (chunk) => { input += chunk; });
process.stdin.on("end", () => {
  process.stdout.write(JSON.stringify(JSON.parse(input).map(([name, ...args]) => motion[name](...args))));
});
