using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using Microsoft.Win32;

namespace StudentManager
{
    internal sealed partial class MainView
    {
        private void EditSelected()
        {
            var row = Selected;
            if (row != null && !row.Archived) Edit(row);
        }

        private void Edit(Student row)
        {
            var dialog = Ui.Open("Editor", w);
            bool adding = row == null;
            dialog.Text("EditorTitle").Text = dialog.Title = adding ? "新增学生" : "编辑学生";
            var id = dialog.Box("StudentId");
            var name = dialog.Box("StudentName");
            var group = dialog.Combo("StudentGroup");
            var chinese = dialog.Box("ChineseScore");
            var math = dialog.Box("MathScore");
            var english = dialog.Box("EnglishScore");
            var note = dialog.Box("StudentNote");
            var error = dialog.Text("EditorError");
            id.Text = adding ? data.NextId() : row.Id;
            id.IsReadOnly = !adding;
            string newGroup = groups.SelectedIndex > 0 ? (string)groups.SelectedItem : Student.Groups[0];
            Ui.SetOptions(group, Student.Groups, adding ? newGroup : row.Group);
            if (!adding)
            {
                name.Text = row.Name;
                chinese.Text = row.Chinese.ToString();
                math.Text = row.Math.ToString();
                english.Text = row.English.ToString();
                note.Text = row.Note;
            }
            Action preview = delegate
            {
                error.Text = "";
                try
                {
                    var draft = Student.Create("A0001", "预览", Student.Groups[0], chinese.Text, math.Text, english.Text);
                    dialog.Text("MeanPreview").Text = draft.Complete
                        ? "预览均分  " + Measures.Format(draft.Average) + "  ·  " + draft.Status : "成绩待录入";
                }
                catch (ArgumentException) { dialog.Text("MeanPreview").Text = "请检查分数"; }
            };
            foreach (var field in new[] { chinese, math, english, id, name, note })
                field.TextChanged += delegate { preview(); };
            preview();
            dialog.Btn("SaveStudent").Click += delegate
            {
                Student saved = null;
                if (!TryCommit(delegate
                {
                    var draft = Student.Create(id.Text, name.Text, (string)group.SelectedItem, chinese.Text, math.Text,
                                               english.Text, note.Text, !adding && row.Starred);
                    if (adding) data.Add(draft);
                    else data.Update(draft, "编辑学生");
                    saved = draft;
                }, error)) return;
                dialog.Close();
                Reset(saved.Id);
                Navigate("Roster");
                Notify((adding ? "已新增 " : "已更新 ") + saved.Name + "  ·  " + saved.Id);
            };
            dialog.Loaded += delegate { if (dialog.IsActive) { name.Focus(); name.SelectAll(); } };
            dialog.Present("CancelEdit");
        }

        private void Transfer(string droppedFile = null)
        {
            var dialog = Ui.Open("Transfer", w);
            var input = dialog.Box("ImportText");
            var status = dialog.Text("ImportStatus");
            var preview = dialog.Text("ImportPreview");
            var commit = dialog.Btn("ImportCsv");
            var exported = matches.ToList();
            dialog.Btn("ExportCsv").IsEnabled = exported.Count > 0;
            dialog.Text("ExportHint").Text = "按名册当前筛选导出全部 " + exported.Count + " 人，包含所有分页。CSV 不含归档状态。";
            List<Student> pending = null;
            Action invalidate = delegate
            {
                pending = null;
                commit.IsEnabled = false;
                status.Text = "内容已更改，请先校验数据。";
                status.Foreground = (Brush)w.FindResource("Muted");
                preview.Text = "前 3 条记录将在这里显示。";
            };
            input.TextChanged += delegate { invalidate(); };
            Action<string> read = file =>
            {
                invalidate();
                if (TryCommit(() => input.Text = Csv.ReadFile(file), status))
                    status.Text = "已读取 " + Path.GetFileName(file) + "，请先校验数据。";
            };
            if (droppedFile != null) read(droppedFile);
            dialog.Btn("FillExample").Click += delegate { input.Text = Csv.Example; };
            dialog.Btn("OpenCsv").Click += delegate
            {
                var file = new OpenFileDialog { Filter = "CSV 文件 (*.csv)|*.csv", CheckFileExists = true };
                if (file.ShowDialog(dialog) == true) read(file.FileName);
            };
            dialog.Btn("CheckImport").Click += delegate
            {
                invalidate();
                if (!TryCommit(() => pending = Csv.Parse(input.Text, data.Rows), status)) return;
                status.Text = "校验通过，待导入 " + pending.Count + " 名学生。";
                status.Foreground = (Brush)w.FindResource("Teal");
                preview.Text = String.Join(Environment.NewLine, pending.Take(3).Select(s =>
                    s.Id + "    " + s.Name + "    " + s.Group + "    " + Ui.Point(s.Chinese) +
                    " / " + Ui.Point(s.Math) + " / " + Ui.Point(s.English)));
                commit.IsEnabled = true;
            };
            commit.Click += delegate
            {
                if (pending == null || !TryCommit(() => data.Import(pending), status)) return;
                dialog.Close();
                Reset(pending[0].Id);
                Navigate("Roster");
                Notify("已导入 " + pending.Count + " 名学生。可一次撤销整批导入。");
            };
            dialog.Btn("ExportCsv").Click += delegate
            {
                var file = new SaveFileDialog { Filter = "CSV 文件 (*.csv)|*.csv", DefaultExt = ".csv",
                                                FileName = "学生名单.csv", OverwritePrompt = true };
                if (file.ShowDialog(dialog) == true)
                {
                    if (TryCommit(() => File.WriteAllText(file.FileName, Csv.Write(exported), new UTF8Encoding(true)), status))
                    {
                        status.Foreground = (Brush)w.FindResource("Teal");
                        status.Text = "已导出 " + exported.Count + " 名学生。";
                    }
                }
            };
            dialog.Present("CloseTransfer");
        }
    }
}
