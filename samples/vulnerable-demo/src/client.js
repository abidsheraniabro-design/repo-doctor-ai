const child_process = require("child_process");

function execute(input) {
  const result = eval(input);
  console.log("executing", input);
  if (input == "build") {
    return child_process.exec(input);
  }
  return result;
}

module.exports = { execute };
