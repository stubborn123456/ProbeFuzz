using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Runtime.Serialization;
using System.Text.RegularExpressions;

namespace StudentManager
{
    // Scores use whole points. A missing score is distinct from a zero.
    [DataContract]
    public sealed class Student
    {
        public static readonly string[] Groups = { "软件一班", "软件二班", "软件三班" };
        public static readonly string[] Subjects = { "三科均分", "语文", "数学", "英语" };

        [DataMember(IsRequired = true)] public string Id { get; private set; }
        [DataMember(IsRequired = true)] public string Name { get; private set; }
        [DataMember(IsRequired = true)] public string Group { get; private set; }
        [DataMember(IsRequired = true)] public int? Chinese { get; private set; }
        [DataMember(IsRequired = true)] public int? Math { get; private set; }
        [DataMember(IsRequired = true)] public int? English { get; private set; }
        [DataMember(IsRequired = true)] public string Note { get; private set; }
        [DataMember(IsRequired = true)] public bool Starred { get; private set; }
        [DataMember(IsRequired = true)] public bool Archived { get; private set; }

        public bool Complete { get { return Chinese.HasValue && Math.HasValue && English.HasValue; } }
        public bool Passed { get { return Complete && Chinese >= 60 && Math >= 60 && English >= 60; } }
        public decimal? Average { get { return (Chinese + Math + English) / 3m; } }
        public string Status
        {
            get { return Archived ? "已归档" : !Complete ? "待录入" : !Passed ? "需关注" :
                         Average >= 90 ? "优秀" : "已及格"; }
        }

        public decimal? Score(int subject)
        {
            switch (subject)
            {
                case 0: return Average;
                case 1: return Chinese;
                case 2: return Math;
                case 3: return English;
                default: throw new ArgumentOutOfRangeException("subject");
            }
        }

        private static int? ParseScore(string value, string field)
        {
            value = (value ?? "").Trim();
            if (value == "") return null;
            int number;
            if (!int.TryParse(value, NumberStyles.None, CultureInfo.InvariantCulture, out number) || number > 100)
                throw new ArgumentException(field + "成绩需为 0–100 的整数，或留空。");
            return number;
        }

        public static Student Create(string id, string name, string group, string chinese,
                                     string math, string english, string note = "",
                                     bool starred = false, bool archived = false)
        {
            id = (id ?? "").Trim().ToUpperInvariant();
            name = (name ?? "").Trim();
            note = (note ?? "").Trim();
            if (!Regex.IsMatch(id, @"^[A-Z][0-9]{4}\z"))
                throw new ArgumentException("学号应由一个字母和四位数字组成。");
            if (!Regex.IsMatch(name, @"^\p{L}[\p{L} ·.'-]{0,15}\z"))
                throw new ArgumentException("请填写 1–16 个字符的姓名，以字母或汉字开头。");
            if (!Groups.Contains(group))
                throw new ArgumentException("请选择有效班级。");
            if (note.Length > 60 || note.Any(char.IsControl))
                throw new ArgumentException("备注限 60 个字符，请勿换行。");
            // Keep exports literal when opened in a spreadsheet.
            if (note.Length != 0 && "=+-@".IndexOf(note[0]) >= 0)
                throw new ArgumentException("备注首字符不能用等号、加号、减号或 @。");
            return new Student {
                Id = id, Name = name, Group = group, Note = note, Starred = starred, Archived = archived,
                Chinese = ParseScore(chinese, "语文"), Math = ParseScore(math, "数学"),
                English = ParseScore(english, "英语")
            };
        }

        public Student WithFlags(bool? starred = null, bool? archived = null)
        {
            var row = (Student)MemberwiseClone();
            row.Starred = starred ?? Starred;
            row.Archived = archived ?? Archived;
            return row;
        }

        public static Student Validate(Student row)
        {
            if (row == null) throw new ArgumentException("发现空白学生记录。");
            return Create(row.Id, row.Name, row.Group, row.Chinese.ToString(), row.Math.ToString(),
                          row.English.ToString(), row.Note, row.Starred, row.Archived);
        }

        public static List<Student> Samples()
        {
            return new List<Student> {
                Create("S1001", "林知夏", Groups[0], "88", "96", "92", "数学学习小组成员，擅长归纳题型。", true),
                Create("S1002", "陈宇航", Groups[0], "72", "81", "75"),
                Create("S1003", "周可欣", Groups[0], "64", "52", "76", "下周跟进数学错题整理。", true),
                Create("S1004", "赵一诺", Groups[0], "90", "", "81", "数学成绩待补录。"),
                Create("S1005", "沈嘉言", Groups[1], "95", "91", "96"),
                Create("S1006", "李沐晴", Groups[1], "84", "88", "83"),
                Create("S1007", "王子川", Groups[1], "58", "64", "49", "建议参加英语阅读小组。"),
                Create("S1008", "苏念安", Groups[1], "76", "70", "79"),
                Create("S1009", "方芷宁", Groups[2], "96", "99", "93", "本周分享学习方法。", true),
                Create("S1010", "何亦辰", Groups[2], "67", "80", "78"),
                Create("S1011", "罗思远", Groups[2], "83", "57", "70"),
                Create("S1012", "唐清禾", Groups[2], "", "", "", "新转入，等待录入。")
            };
        }
    }

    public sealed class Measures
    {
        public readonly int Total;
        public readonly int Count;
        public readonly int Passed;
        public readonly decimal? Mean;
        public readonly decimal? Highest;
        public readonly decimal? Lowest;
        public readonly int[] Bands = new int[5]; // 90+, 80+, 70+, 60+, below 60

        public Measures(IEnumerable<Student> source, int subject = 0)
        {
            var rows = source.ToList();
            Total = rows.Count;
            decimal sum = 0;
            foreach (var row in rows)
            {
                var score = row.Score(subject);
                if (!score.HasValue) continue;
                decimal value = score.Value;
                Count++;
                sum += value;
                if (subject == 0 ? row.Passed : value >= 60) Passed++;
                if (!Highest.HasValue || value > Highest) Highest = value;
                if (!Lowest.HasValue || value < Lowest) Lowest = value;
                Bands[value >= 90 ? 0 : value >= 80 ? 1 : value >= 70 ? 2 : value >= 60 ? 3 : 4]++;
            }
            if (Count > 0) Mean = sum / Count;
        }

        public static string Format(decimal? value)
        {
            return value.HasValue
                ? decimal.Round(value.Value, 1, MidpointRounding.AwayFromZero).ToString("0.0", CultureInfo.InvariantCulture)
                : "—";
        }
        public string PassRate { get { return Count == 0 ? "—" : Format(Passed * 100m / Count) + "%"; } }
    }

    public sealed class Activity
    {
        public string When { get; private set; }
        public string Action { get; private set; }
        public string Description { get; private set; }
        public int Active { get; private set; }
        public Activity(string action, string detail, int count)
        {
            When = DateTime.Now.ToString("HH:mm:ss", CultureInfo.InvariantCulture);
            Action = action;
            Description = detail;
            Active = count;
        }
    }

    public sealed class Roster
    {
        private sealed class Revision
        {
            public List<Student> Before, After;
            public string Verb, Detail, Id;
        }

        public const int Limit = 2000;
        private const int HistoryLimit = 30;
        private readonly Action<List<Student>> save;
        private List<Student> rows;
        private readonly List<Revision> past = new List<Revision>(), future = new List<Revision>();
        private readonly List<Activity> log = new List<Activity>();
        public bool CanUndo { get { return past.Count != 0; } }
        public bool CanRedo { get { return future.Count != 0; } }
        public IEnumerable<Student> Rows { get { return rows.AsReadOnly(); } }
        public IEnumerable<Activity> Activities { get { return log.AsReadOnly(); } }

        public Roster(IEnumerable<Student> source, Action<List<Student>> persist)
        {
            rows = source.Select(Student.Validate).ToList();
            ValidateSet(rows);
            save = persist;
        }

        public static void ValidateSet(ICollection<Student> data)
        {
            if (data.Count > Limit) throw new ArgumentException("含归档在内最多保存 2000 条记录。");
            var ids = new HashSet<string>();
            foreach (var row in data)
                if (!ids.Add(row.Id))
                    throw new ArgumentException("学号 " + row.Id + " 已存在，请换一个学号。");
        }

        public string NextId()
        {
            var used = new HashSet<string>(rows.Select(s => s.Id));
            for (int i = 1001; i <= 9999; i++)
            {
                var id = "S" + i.ToString(CultureInfo.InvariantCulture);
                if (!used.Contains(id)) return id;
            }
            throw new InvalidOperationException();
        }

        public IEnumerable<Student> Find(string text, string group, string state, int order)
        {
            text = (text ?? "").Trim();
            var result = rows.Where(s => s.Archived == (state == "已归档") &&
                (string.IsNullOrEmpty(group) || group == "全部班级" || s.Group == group) &&
                (s.Id.IndexOf(text, StringComparison.OrdinalIgnoreCase) >= 0 ||
                 s.Name.IndexOf(text, StringComparison.OrdinalIgnoreCase) >= 0));
            switch (state)
            {
                case "已标星": result = result.Where(s => s.Starred); break;
                case "全部及格": result = result.Where(s => s.Passed); break;
                case "优秀": case "需关注": case "待录入":
                    result = result.Where(s => s.Status == state); break;
            }
            switch (order)
            {
                case 1: return result.OrderByDescending(s => s.Average).ThenBy(s => s.Id, StringComparer.Ordinal);
                case 2: return result.OrderBy(s => s.Average ?? 101m).ThenBy(s => s.Id, StringComparer.Ordinal);
                case 3: return result.OrderBy(s => s.Name, StringComparer.Create(CultureInfo.GetCultureInfo("zh-CN"), true))
                                     .ThenBy(s => s.Id, StringComparer.Ordinal);
                default: return result.OrderBy(s => s.Id, StringComparer.Ordinal);
            }
        }

        private void Record(string verb, string description)
        {
            log.Insert(0, new Activity(verb, description, rows.Count(s => !s.Archived)));
            if (log.Count > 100) log.RemoveAt(log.Count - 1);
        }

        // Persist before committing in-memory state or modifying either history stack.
        private void Commit(List<Student> next, string verb, string detail, string id)
        {
            ValidateSet(next);
            save(next);
            past.Add(new Revision { Before = rows, After = next, Verb = verb, Detail = detail, Id = id });
            if (past.Count > HistoryLimit) past.RemoveAt(0);
            rows = next;
            future.Clear();
            Record(verb, detail);
        }

        public void Add(Student row)
        {
            Commit(rows.Concat(new[] { row }).ToList(), "新增学生", row.Id + "  " + row.Name + "  ·  " + row.Group, row.Id);
        }

        public void Update(Student row, string verb)
        {
            var next = rows.ToList();
            int index = next.FindIndex(s => s.Id == row.Id);
            if (index < 0) throw new ArgumentException("学生记录已不存在。");
            next[index] = row;
            Commit(next, verb, row.Id + "  " + row.Name + "  ·  " + row.Group, row.Id);
        }

        public void Import(IList<Student> data)
        {
            if (data.Count == 0) throw new ArgumentException("没有可导入的数据。");
            Commit(rows.Concat(data).ToList(), "批量导入", "新增 " + data.Count + " 名学生", data[0].Id);
        }

        public string MoveHistory(bool undo)
        {
            var from = undo ? past : future;
            var to = undo ? future : past;
            if (from.Count == 0) throw new InvalidOperationException("没有可恢复的操作。");
            var change = from[from.Count - 1];
            var next = undo ? change.Before : change.After;
            save(next);
            rows = next;
            to.Add(change);
            from.RemoveAt(from.Count - 1);
            Record(undo ? "撤销" : "重做", change.Verb + "  ·  " + change.Detail);
            return change.Id;
        }
    }
}
