using System;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;

namespace StudentManager
{
    internal sealed partial class MainView
    {
        private void RefreshAnalysis()
        {
            string group = (string)analysisGroup.SelectedItem;
            int index = subject.SelectedIndex;
            if (group == null || index < 0) return;
            var rows = data.Find("", group, "", 0).ToArray();
            var stats = new Measures(rows, index);
            w.Text("Analysed").Text = stats.Count + " / " + stats.Total;
            w.Text("AnalysedHint").Text = (stats.Total - stats.Count) + " 人成绩待录入";
            w.Text("AnalysisMean").Text = Measures.Format(stats.Mean);
            w.Text("AnalysisRate").Text = stats.PassRate;
            w.Text("AnalysisRateHint").Text = index == 0 ? "每科均达到 60 分" : Student.Subjects[index] + "达到 60 分";
            w.Text("Highest").Text = Measures.Format(stats.Highest);
            w.Text("HighestHint").Text = "最低分  " + Measures.Format(stats.Lowest);
            w.Text("BandHint").Text = "已统计 " + stats.Count + " 人";
            w.Text("BandExplanation").Text = index == 0
                ? "按三科均分划分区间。及格率要求每一科都及格，均分达到 60 分仍可能有单科未及格。"
                : "仅统计该科已有成绩的学生。空白成绩不计入分母，0 分参与统计。";
            for (int i = 0; i < stats.Bands.Length; i++)
            {
                Ui.Bar(w.Get<Grid>("Band" + i), stats.Bands[i], stats.Count);
                w.Text("BandCount" + i).Text = stats.Bands[i] + " 人";
            }
            for (int i = 0; i < 3; i++)
            {
                var values = new Measures(rows, i + 1);
                w.Text("SubjectMean" + i).Text = Measures.Format(values.Mean);
                w.Text("SubjectCount" + i).Text = values.Count + " 人";
            }
            var panel = w.Get<StackPanel>("RankRows");
            panel.Children.Clear();
            w.Text("NoRanks").Visibility = Ui.Show(stats.Count == 0);
            w.Text("RankHint").Visibility = Ui.Show(stats.Count > 0);
            var leaders = rows.Where(s => s.Score(index).HasValue).OrderByDescending(s => s.Score(index))
                              .ThenBy(s => s.Id, StringComparer.Ordinal).Take(5);
            int rank = 0;
            foreach (var student in leaders)
            {
                rank++;
                string id = student.Id;
                var score = Measures.Format(student.Score(index));
                var item = new Button
                {
                    Style = (Style)w.FindResource("Flat"), Padding = new Thickness(10, 0, 10, 0),
                    HorizontalContentAlignment = HorizontalAlignment.Stretch, Height = 44,
                    Background = rank == 1 ? (Brush)w.FindResource("Mint") : Brushes.White,
                    ToolTip = "前往 " + student.Name + " 的个人详情"
                };
                AutomationProperties.SetAutomationId(item, "Rank" + rank);
                AutomationProperties.SetName(item, "第 " + rank + " 名 " + student.Name + " " + score);
                var grid = new Grid();
                // Use a shared size for name and class, with the score aligned on the right.
                grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(36) });
                grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(126) });
                grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(110) });
                grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(62) });
                AddCell(grid, 0, rank.ToString("00"), "Teal", false);
                AddCell(grid, 1, student.Name, "Ink", true);
                AddCell(grid, 2, student.Group, "Muted", false);
                AddCell(grid, 3, score, "Teal", true);
                item.Content = grid;
                item.Click += delegate { Reset(id); Navigate("Roster"); Notify("已定位 " + id + " 的学生详情。"); };
                panel.Children.Add(item);
            }
        }

        private void AddCell(Grid parent, int col, string value, string color, bool bold)
        {
            var text = new TextBlock
            {
                Text = value, TextTrimming = TextTrimming.CharacterEllipsis,
                FontWeight = bold ? FontWeights.SemiBold : FontWeights.Normal,
                Foreground = (Brush)w.FindResource(color),
                HorizontalAlignment = col == 3 ? HorizontalAlignment.Right : HorizontalAlignment.Left,
                VerticalAlignment = VerticalAlignment.Center
            };
            Grid.SetColumn(text, col);
            parent.Children.Add(text);
        }
    }
}
