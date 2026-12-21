const page = document.body.dataset.page;
const content = document.getElementById("content");
const message = document.getElementById("message");
const csrf = document.querySelector('meta[name="csrf"]').content;
const labels = {student: "Оқушы", teacher: "Мұғалім", admin: "Әкімші"};

async function api(path, method = "GET", data) {
  const response = await fetch("/api/" + path, {
    method,
    headers: {"Content-Type": "application/json", "X-CSRF-Token": csrf},
    body: data === undefined ? undefined : JSON.stringify(data)
  });
  const result = await response.json();
  if (!response.ok) {
    const detail = result.detail;
    throw new Error(Array.isArray(detail) ? detail.map(e => e.loc.at(-1) + " — " + e.msg).join(" · ") : detail || "Сұрау орындалмады.");
  }
  return result;
}

function notify(text, failed = false) {
  message.className = text ? "alert alert-" + (failed ? "danger" : "success") : "";
  message.textContent = text;
}

function run(task) {
  return Promise.resolve().then(task).catch(error => notify(error.message, true));
}

function form(id, task) {
  const node = document.getElementById(id);
  node?.addEventListener("submit", event => {
    event.preventDefault();
    const button = node.querySelector('button:not([type]), button[type="submit"]');
    button.disabled = true;
    run(() => task(Object.fromEntries(new FormData(node)), node)).finally(() => button.disabled = false);
  });
  return node;
}

function node(tag, text = "", css = "") {
  const element = document.createElement(tag);
  element.textContent = text;
  element.className = css;
  return element;
}

function button(text, click, css = "btn-outline-secondary") {
  if (document.body.dataset.showcase === "1" && text === "Жою") {
    return document.createDocumentFragment();
  }
  const element = node("button", text, "btn btn-sm " + css);
  element.type = "button";
  element.addEventListener("click", () => run(click));
  return element;
}

function table(target, headings, rows) {
  if (!rows.length) {
    target.replaceChildren(node("p", "Деректер жоқ.", "empty"));
    return;
  }
  const wrapper = node("div", "", "table-responsive");
  const grid = node("table", "", "table");
  const header = grid.createTHead().insertRow();
  headings.forEach(title => header.append(node("th", title)));
  const body = grid.createTBody();
  rows.forEach(values => {
    const row = body.insertRow();
    values.forEach(value => {
      const cell = row.insertCell();
      if (value instanceof Node) cell.append(value);
      else cell.textContent = value ?? "—";
    });
  });
  wrapper.append(grid);
  target.replaceChildren(wrapper);
}

function gradeTable(target, grades, action) {
  const columns = ["Күні", "Баға", "Мұғалім", "Пікір"];
  if (action) columns.push("Әрекет");
  table(target, columns, grades.map(grade => {
    const date = grade.grade_date.split("-").reverse().join(".");
    const cells = [date, node("span", grade.value, "grade grade-" + grade.value), grade.teacher_name, grade.comment || "—"];
    if (action) cells.push(action(grade));
    return cells;
  }));
}

function showHistory(title, grades) {
  document.getElementById("history-title").textContent = title;
  gradeTable(document.getElementById("history-body"), grades);
  document.getElementById("history").showModal();
}

function card(title, value, description, click) {
  const col = node("div", "", "col-md-4");
  const box = click ? button("", click, "stat grade-subject-card h-100") : node("article", "", "stat h-100");
  box.append(node("h2", title), node("strong", value), node("small", description, "muted"));
  col.append(box);
  content.append(col);
}

function options(select, values, placeholder) {
  select.replaceChildren(new Option(placeholder, ""));
  values.forEach(([value, label]) => select.add(new Option(label, value)));
}

const menu = document.querySelector(".menu-toggle");
menu.addEventListener("click", () => menu.setAttribute("aria-expanded", String(document.body.classList.toggle("menu-open"))));
document.getElementById("logout")?.addEventListener("click", () => run(async () => {
  await api("logout", "POST");
  location.href = "/login";
}));
form("login", async data => {
  await api("login", "POST", data);
  location.href = "/dashboard";
});

async function statistics() {
  const stats = await api("statistics");
  content.replaceChildren();
  card("Оқушылар", stats.students, "Тіркелген оқушылар");
  card("Пәндер", stats.subjects, "Оқу пәндері");
  card("Бағалар", stats.grades, "Журналдағы бағалар");
}

async function subjectCards() {
  const subjects = await api("subjects");
  const grades = await api("grades");
  const period = document.getElementById("period");
  const average = rows => rows.length ? (rows.reduce((sum, grade) => sum + grade.value, 0) / rows.length).toFixed(2) : "—";
  function semester(day) {
    const year = Number(day.slice(0, 4));
    return Number(day.slice(5, 7)) >= 9 ? year + ":1" : (year - 1) + ":2";
  }
  function render() {
    const filtered = period?.value ? grades.filter(grade => semester(grade.grade_date) === period.value) : grades;
    const summary = document.getElementById("period-summary");
    if (summary) {
      const latest = filtered.slice(0, 3).map(grade => grade.subject_name + " — " + grade.value);
      summary.textContent = "Орташа балл: " + average(filtered) + " · Баға саны: " + filtered.length +
        (latest.length ? " · Соңғы бағалар: " + latest.join(", ") : "");
    }
    content.replaceChildren();
    if (!subjects.length) content.append(node("p", "Пәндер жоқ.", "empty"));
    subjects.forEach(subject => {
      const list = filtered.filter(grade => grade.subject_id === subject.id);
      card(subject.name, average(list), list.length + " баға · Бағалар тарихы", () => showHistory(subject.name, list));
    });
  }
  if (period) {
    const semesters = [...new Set(grades.map(grade => semester(grade.grade_date)))];
    for (const key of semesters) {
      const [year, number] = key.split(":");
      period.add(new Option(year + "–" + (Number(year) + 1) + " · " + number + "-семестр", key));
    }
    period.addEventListener("change", render);
  }
  render();
}

async function studentList(filters = {}, page = 1) {
  const result = await api("students?" + new URLSearchParams({...filters, page}));
  table(content, ["Аты-жөні", "Сынып", "Әрекет"], result.items.map(student => [
    student.full_name, student.class_name,
    button("Бағаларды көру", async () => showHistory(student.full_name, await api("grades?student_id=" + student.id)))
  ]));
  const pagination = document.getElementById("pagination");
  pagination.replaceChildren();
  if (page > 1) pagination.append(button("Алдыңғы", () => studentList(filters, page - 1)));
  if (page * 20 < result.total) pagination.append(button("Келесі", () => studentList(filters, page + 1)));
}

async function journal() {
  const grade = document.getElementById("grade");
  const student = grade.elements.student_id;
  const subject = grade.elements.subject_id;
  const cancel = document.getElementById("cancel-edit");
  let editId = null;
  let generation = 0;
  function clearEdit() {
    editId = null;
    cancel.hidden = true;
    grade.elements.comment.value = "";
  }
  async function history() {
    const current = ++generation;
    if (!student.value || !subject.value) {
      content.textContent = "Оқушы мен пәнді таңдаңыз.";
      return;
    }
    content.textContent = "Жүктелуде…";
    try {
      const rows = await api("grades?" + new URLSearchParams({student_id: student.value, subject_id: subject.value}));
      if (current !== generation) return;
      gradeTable(content, rows, entry => {
        const actions = node("div", "", "d-flex gap-2");
        actions.append(button("Өңдеу", () => {
          editId = entry.id;
          grade.elements.value.value = entry.value;
          grade.elements.comment.value = entry.comment;
          cancel.hidden = false;
          grade.elements.value.focus();
        }), button("Жою", async () => {
          if (!confirm("Бағаны жою керек пе?")) return;
          await api("grades/" + entry.id, "DELETE");
          clearEdit();
          await loadJournal(true);
        }, "btn-outline-danger"));
        return actions;
      });
    } catch (error) {
      if (current === generation) content.textContent = error.message;
    }
  }
  form("grade", async data => {
    const payload = {value: Number(data.value), comment: data.comment};
    if (editId) await api("grades/" + editId, "PATCH", payload);
    else await api("grades", "POST", {...payload, student_id: Number(data.student_id), subject_id: Number(data.subject_id)});
    clearEdit();
    notify("Баға сақталды.");
    await loadJournal(true);
  });
  cancel.addEventListener("click", clearEdit);
  [student, subject].forEach(select => select.addEventListener("change", () => { clearEdit(); history(); }));
  const [groups, subjects] = await Promise.all([api("groups"), api("subjects")]);
  const groupFilter = document.getElementById("journal-group");
  const subjectFilter = document.getElementById("journal-subject");
  const grid = document.getElementById("journal-table");
  const historyPanel = document.getElementById("journal-history");
  options(groupFilter, groups.map(name => [name, name]), "Топты таңдаңыз");
  options(subjectFilter, subjects.map(item => [item.id, item.name]), "Пәнді таңдаңыз");
  if (groups.length === 1) groupFilter.value = groups[0];
  if (subjects.length === 1) subjectFilter.value = subjects[0].id;

  async function loadJournal(keepStudent = false) {
    const request = ++generation;
    const selected = keepStudent ? student.value : "";
    clearEdit();
    grade.hidden = historyPanel.hidden = true;
    grid.textContent = subjects.length ? "Топ пен пәнді таңдаңыз." : "Әкімші мұғалімге пән бекітуі керек.";
    if (!groupFilter.value || !subjectFilter.value) return;
    grid.textContent = "Жүктелуде…";
    try {
      const result = await api("journal?" + new URLSearchParams({class_name: groupFilter.value, subject_id: subjectFilter.value}));
      if (request !== generation) return;
      options(student, result.students.map(item => [item.id, item.full_name]), "Оқушыны таңдаңыз");
      options(subject, subjects.map(item => [item.id, item.name]), "Пәнді таңдаңыз");
      subject.value = subjectFilter.value;
      const dates = [...new Set(result.grades.map(item => item.grade_date))].sort().reverse();
      const byPupil = new Map();
      for (const entry of result.grades) {
        const key = entry.student_id + ":" + entry.grade_date;
        if (!byPupil.has(key)) byPupil.set(key, []);
        byPupil.get(key).push(entry.value);
      }
      function choose(id) {
        clearEdit();
        student.value = id;
        grade.hidden = historyPanel.hidden = false;
        history();
        grade.elements.value.focus();
      }
      table(grid, ["Оқушы", "Әрекет", ...dates.map(day => day.split("-").reverse().join("."))],
        result.students.map(pupil => [
          pupil.full_name, button("Баға қою", () => choose(pupil.id), "btn-primary"),
          ...dates.map(day => byPupil.get(pupil.id + ":" + day)?.join(", ") || "—")
        ]));
      if (selected && result.students.some(item => String(item.id) === selected)) choose(selected);
    } catch (error) {
      if (request === generation) grid.textContent = error.message;
    }
  }
  [groupFilter, subjectFilter].forEach(filter => filter.addEventListener("change", () => loadJournal()));
  await loadJournal();
}

async function administration() {
  const [users, subjects, groups] = await Promise.all([api("users"), api("subjects"), api("groups")]);
  const teachers = users.filter(user => user.role === "teacher");
  const teacherOptions = teachers.map(user => [user.id, user.full_name + " · " + user.username]);
  const assignment = document.getElementById("assign-teacher");
  const subjectSelect = assignment.elements.subject_id;
  const teacherSelect = assignment.elements.teacher_id;
  const selectedSubject = subjectSelect.value;
  options(subjectSelect, subjects.map(subject => [subject.id, subject.name]), "Пәнді таңдаңыз");
  options(teacherSelect, teacherOptions, "Мұғалімді таңдаңыз");
  if (subjects.some(subject => String(subject.id) === selectedSubject)) subjectSelect.value = selectedSubject;
  const updateAssignment = () => {
    const subject = subjects.find(item => String(item.id) === subjectSelect.value);
    const teacher = teachers.find(item => item.id === subject?.teacher_id);
    teacherSelect.value = teacher ? teacher.id : "";
    document.getElementById("assignment-status").textContent =
      !teachers.length ? "Алдымен пайдаланушыға «Мұғалім» рөлін беріңіз." :
      !subjects.length ? "Алдымен пән қосыңыз." :
      !subject ? "Пәнді таңдаңыз." :
      teacher ? "Бекітілген мұғалім: " + teacher.full_name : "Бұл пәнге мұғалім бекітілмеген.";
  };
  subjectSelect.onchange = updateAssignment;
  updateAssignment();
  assignment.querySelector("button").disabled = !teachers.length || !subjects.length;
  const account = document.getElementById("account");
  const groupOptions = groups.map(name => [name, name]);
  const selectedGroup = account.elements.class_name.value;
  options(account.elements.class_name, groupOptions, "Топты таңдаңыз");
  if (groups.includes(selectedGroup)) account.elements.class_name.value = selectedGroup;
  document.getElementById("groups").textContent = groups.join(" · ") || "Топтар жоқ.";
  table(document.getElementById("users"), ["Аты-жөні", "Логин", "Сынып", "Рөл", "Әрекет"], users.map(user => {
    let role = labels[user.role];
    const actions = node("div", "", "d-flex flex-wrap gap-2");
    let group = user.class_name;
    if (user.role !== "admin") {
      group = node("select", "", "form-select");
      group.setAttribute("aria-label", "Топ");
      options(group, groupOptions, "Топты таңдаңыз");
      group.value = groups.includes(user.class_name) ? user.class_name : "";
      role = node("select", "", "form-select");
      role.setAttribute("aria-label", "Рөл");
      ["student", "teacher"].forEach(key => role.add(new Option(labels[key], key)));
      role.value = user.role;
      actions.append(button("Рөл мен топты сақтау", async () => {
        await api("users/" + user.id, "PATCH", {role: role.value, class_name: group.value});
        await administration();
      }), button("Жою", async () => {
        if (!confirm("Тіркелгіні жою керек пе?")) return;
        await api("users/" + user.id, "DELETE");
        await administration();
      }, "btn-outline-danger"));
      const password = node("input", "", "form-control");
      password.type = "password";
      password.autocomplete = "new-password";
      password.placeholder = "Жаңа құпиясөз";
      password.setAttribute("aria-label", password.placeholder);
      actions.append(password, button("Құпиясөзді жаңарту", async () => {
        await api("users/" + user.id, "PATCH", {role: user.role, password: password.value});
        password.value = "";
        notify("Құпиясөз жаңартылды.");
      }));
    }
    return [user.full_name, user.username, group, role, actions];
  }));
  table(content, ["Пән", "Мұғалім", "Әрекет"], subjects.map(subject => {
    const name = node("input", "", "form-control");
    name.value = subject.name;
    name.maxLength = 100;
    name.setAttribute("aria-label", "Пән атауы");
    const teacher = node("select", "", "form-select");
    teacher.setAttribute("aria-label", "Мұғалім");
    options(teacher, teacherOptions, "Бекітілмеген");
    teacher.value = subject.teacher_id ?? "";
    const actions = node("div", "", "d-flex gap-2");
    actions.append(button("Сақтау", async () => {
      await api("subjects/" + subject.id, "PUT", {name: name.value, teacher_id: Number(teacher.value) || null});
      notify("Пән сақталды.");
      await administration();
    }), button("Жою", async () => {
      if (!confirm("Пәнді және оның бағаларын жою керек пе?")) return;
      await api("subjects/" + subject.id, "DELETE");
      await administration();
    }, "btn-outline-danger"));
    return [name, teacher, actions];
  }));
}

form("search", data => studentList(data));
form("assign-teacher", async data => {
  const subject = await api("subjects/" + data.subject_id + "/teacher", "PATCH",
    {teacher_id: Number(data.teacher_id)});
  await administration();
  notify("Мұғалім бекітілді: " + subject.name + ".");
});
form("group", async (data, element) => {
  await api("groups", "POST", data);
  element.reset();
  notify("Топ қосылды.");
  await administration();
});
form("account", async (data, element) => {
  await api("users", "POST", data);
  element.reset();
  notify("Тіркелгі жасалды.");
  await administration();
});
form("subject", async (data, element) => {
  await api("subjects", "POST", data);
  element.reset();
  await administration();
});
document.getElementById("demo")?.addEventListener("click", () => run(async () => {
  content.textContent = "GET /api/statistics · HTTP 200\n" + JSON.stringify(await api("statistics"), null, 2);
}));
async function loadStudents() {
  const groups = await api("groups");
  options(document.getElementById("search").elements.class_name,
    groups.map(name => [name, name]), "Барлық топ");
  await studentList();
}

const loaders = {home: statistics, subjects: subjectCards, dashboard: subjectCards, students: loadStudents, teacher: journal, admin: administration};
if (loaders[page]) run(loaders[page]);
