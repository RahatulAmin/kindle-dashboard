const text = (max, min = 1) => (value) =>
  typeof value === "string" && [...value].length <= max &&
  (min === 0 || value.trim().length >= min);
const singleLine = (max) => (value) =>
  text(max)(value) && !/[\p{C}\p{Zl}\p{Zp}]/u.test(value);
const number = (min, max = Number.MAX_SAFE_INTEGER) => (value) =>
  Number.isSafeInteger(value) && value >= min && value <= max;
const bool = (value) => typeof value === "boolean";
const nullable = (validate) => (value) => value === null || validate(value);
const date = (value) =>
  typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value) &&
  Number.isFinite(Date.parse(value)) && new Date(value).toISOString().slice(0, 10) === value;
const timestamp = (value) =>
  typeof value === "string" &&
  /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?(Z|[+-]\d{2}:\d{2})$/.test(value) &&
  date(value.slice(0, 10)) && Number.isFinite(Date.parse(value));
const source = singleLine(80);
const reference = singleLine(160);

const list = {
  completed: bool, due_from: date, due_to: date, source, external_ref: reference,
  updated_since: timestamp, limit: number(1, 25), offset: number(0, 10000),
};
const entry = {
  title: singleLine(160), description: text(4000, 0),
  priority: (value) => ["low", "normal", "high"].includes(value),
  kindle_visible: bool, source, external_ref: reference, expected_updated_at: timestamp,
};
const task = { ...entry, due_date: nullable(date), position: number(0, 999999) };
const deadline = {
  ...entry, due_date: date, archived: bool,
  due_time: nullable((value) => typeof value === "string" &&
    /^([01]\d|2[0-3]):[0-5]\d(:[0-5]\d(\.\d{1,6})?)?$/.test(value)),
};
const version = { id: number(1), expected_updated_at: timestamp };
const operations = {
  list_tasks: [list],
  create_task: [{ ...task, completed: bool }],
  update_task: [{ ...task, ...version }, ["id", "expected_updated_at"]],
  complete_task: [version, ["id", "expected_updated_at"]],
  reopen_task: [version, ["id", "expected_updated_at"]],
  list_deadlines: [list],
  create_deadline: [{ ...deadline, completed: bool }],
  update_deadline: [{ ...deadline, ...version, completed: bool }, ["id", "expected_updated_at"]],
  read_briefing: [{}],
  publish_briefing: [{
    title: singleLine(80),
    lines: (value) => Array.isArray(value) && value.length <= 6 && value.every(singleLine(100)),
  }, ["title", "lines"]],
};

export function isObject(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

export function validSubmission(value) {
  if (!isObject(value) || Object.keys(value).length !== 2 ||
      typeof value.operation !== "string" || !Object.hasOwn(operations, value.operation) ||
      !isObject(value.input)) return false;
  const { operation, input } = value;
  const [fields, required = []] = operations[operation];
  if (!Object.entries(input).every(([key, field]) => Object.hasOwn(fields, key) && fields[key](field)) ||
      !required.every((key) => Object.hasOwn(input, key))) return false;
  if (operation.startsWith("list_")) {
    return !input.due_from || !input.due_to || input.due_from <= input.due_to;
  }
  if (Object.hasOwn(fields, "source") &&
      (Object.hasOwn(input, "source") !== Object.hasOwn(input, "external_ref"))) return false;
  if (operation.startsWith("create_") && !input.source) {
    return !!input.title && !input.expected_updated_at && (operation === "create_task" || !!input.due_date);
  }
  if (operation.startsWith("update_")) return Object.keys(input).length > 2;
  return true;
}
