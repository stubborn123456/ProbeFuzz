using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using StudentManager;

// Runs independently of the GUI or ProbeFuzz. No user profile is opened.
public static class DomainTests
{
    private static int checks;

    private static void Check(bool value, string label)
    {
        if (!value) throw new Exception("Check failed: " + label);
        checks++;
    }

    private static void Throws<T>(Action action, string label) where T : Exception
    {
        try { action(); }
        catch (T) { checks++; return; }
        throw new Exception("Expected " + typeof(T).Name + ": " + label);
    }

    private static Student S(string id, string math, string note = "")
    {
        return Student.Create(id, "方舟", "软件一班", "100", math, "80", note);
    }

    private static void Main()
    {
        var data = new Roster(Student.Samples(), _ => { });
        var overall = new Measures(data.Rows);
        Check(overall.Total == 12 && overall.Count == 10, "incomplete rows");
        Check(overall.Mean == 78.4m && overall.PassRate == "70.0%", "mean and pass rate");
        Check(overall.Bands.SequenceEqual(new[] { 3, 1, 4, 1, 1 }), "distribution");
        var group = data.Find("", "软件一班", "全部状态", 0);
        var math = new Measures(group, 2);
        Check(math.Count == 3 && Measures.Format(math.Mean) == "76.3" && math.PassRate == "66.7%", "subject statistics");
        Check(new Measures(group, 1).Count == 4, "partially recorded subject");
        Check(new Measures(data.Find("not found", "", "", 0)).PassRate == "—", "empty result");
        Check(Measures.Format(new Measures(new[] { S("A0001", "") }).Mean) == "—", "only unfinished grades");
        Check(S("a0001", "0").Math == 0 && S("a0001", "0").Status == "需关注", "zero is not missing");
        Check(S("a0001", "60").Passed && S("a0001", "100").Status == "优秀", "boundary grades");
        Check(data.Find("s100", "软件一班", "需关注", 0).Single().Name == "周可欣", "combined filters");
        Check(data.Find("", "", "已标星", 0).Count() == 3, "starred");
        Check(data.Find("", "", "全部及格", 0).Count() == 7, "passed includes excellent");
        Check(data.Find("", "", "", 1).First().Id == "S1009", "sort high");
        Check(data.Find("", "", "", 2).First().Id == "S1007", "sort low");
        Check(!data.Find("", "", "", 2).Last().Complete, "missing grades sort last");
        Check(data.NextId() == "S1013", "id generation");
        foreach (string x in new[] { "-1", "100.1", "101", "abc", "999999999999" })
            Throws<ArgumentException>(() => S("B0001", x), "invalid mark " + x);
        Throws<ArgumentException>(() => S("1001", ""), "id format");
        Throws<ArgumentException>(() => S("A1234", "1", "=1+1"), "formula in note");
        Throws<ArgumentException>(() => data.Add(S("s1001", "80")), "duplicate");
        Check(!data.CanUndo, "no history for rejected change");
        var first = data.Rows.First();
        data.Update(first.WithFlags(archived: true), "归档");
        Check(data.Find("", "", "", 0).Count() == 11 && data.Find("", "", "已归档", 0).Single().Id == "S1001", "archive");
        Throws<ArgumentException>(() => data.Add(S("S1001", "1")), "archive reserves id");
        data.MoveHistory(true);
        Check(data.Rows.First().Starred && !data.Rows.First().Archived && data.CanRedo, "undo");
        data.MoveHistory(false);
        Check(data.Rows.First().Archived, "redo");
        data.MoveHistory(true);
        data.Add(S("B0001", "", "标点,引号\"演示\""));
        Check(!data.CanRedo && data.Activities.Count() == 5, "branch after undo");
        string csv = Csv.Write(data.Rows);
        var read = Csv.Parse(csv, new Student[0]);
        Check(read.Count == 13 && read[0].Starred && read.Last().Note == "标点,引号\"演示\"" && read.Last().Math == null, "CSV round-trip");
        Throws<ArgumentException>(() => Csv.Parse(Csv.Example + "\r\nX1", data.Rows), "partial batch");
        Throws<ArgumentException>(() => Csv.Parse(Csv.Example + "\r\nT2001,陈丽,软件一班,1,2,3", data.Rows), "batch duplicate");
        Throws<ArgumentException>(() => Csv.Parse(Csv.Header, data.Rows), "header only");
        Throws<ArgumentException>(() => Csv.Parse(csv, data.Rows), "existing duplicate");
        data.Import(Csv.Parse(Csv.Example, data.Rows));
        Check(data.Rows.Count() == 15, "import");
        data.MoveHistory(true);
        Check(data.Rows.Count() == 13, "atomic undo import");
        bool fail = true;
        var small = new Roster(new Student[0], _ => { if (fail) throw new IOException(); });
        Throws<IOException>(() => small.Add(first), "failed write");
        Check(!small.CanUndo && !small.Rows.Any(), "failed write unchanged");
        fail = false;
        small.Add(first);
        fail = true;
        Throws<IOException>(() => small.MoveHistory(true), "failed undo");
        Check(small.CanUndo && !small.CanRedo && small.Rows.Count() == 1, "failed undo unchanged");
        fail = false;
        for (int i = 0; i < 40; i++) small.Update(first.WithFlags(starred: i % 2 == 0), "标星");
        for (int i = 0; i < 30; i++) small.MoveHistory(true);
        Check(!small.CanUndo && small.CanRedo, "bounded history");
        using (var demo = new Workspace(null)) demo.Data.Add(S("Z0001", "99"));
        using (var demo = new Workspace(null)) Check(demo.Data.Rows.Count() == 12, "demo restart");
        string folder = Path.Combine(Path.GetTempPath(), "StudentManager-test-" + Guid.NewGuid().ToString("N"));
        try
        {
            using (var local = new Workspace(folder))
            {
                Throws<IOException>(() => { using (var other = new Workspace(folder)) { } }, "exclusive local profile");
                local.Data.Add(S("T9999", "42"));
                local.Data.Add(S("T9998", "0"));
            }
            using (var local = new Workspace(folder))
                Check(local.Data.Rows.Count() == 14 && local.Data.Rows.Last().Math == 0, "restore after restart");
            string file = Path.Combine(folder, "students.json");
            Check(File.Exists(file + ".bak"), "previous version retained");
            File.WriteAllText(file, "{");
            bool error = false;
            try { using (var local = new Workspace(folder)) { } }
            catch (System.Runtime.Serialization.SerializationException) { error = true; }
            Check(error && File.ReadAllText(file) == "{", "bad data never overwritten");
        }
        finally
        {
            if (Directory.Exists(folder))
            {
                foreach (string name in new[] { "students.json", "students.json.bak", "workspace.lock" })
                    File.Delete(Path.Combine(folder, name));
                Directory.Delete(folder);
            }
        }
        Console.WriteLine("StudentManager domain checks passed: " + checks);
    }
}
