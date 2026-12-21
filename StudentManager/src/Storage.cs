using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Runtime.Serialization;
using System.Runtime.Serialization.Json;
using System.Text;
using Microsoft.VisualBasic.FileIO;

namespace StudentManager
{
    [DataContract]
    internal sealed class Document
    {
        [DataMember(IsRequired = true)] public int Version;
        [DataMember(IsRequired = true)] public List<Student> Students;
    }

    public sealed class Workspace : IDisposable
    {
        private readonly string file;
        private FileStream lease;
        private readonly DataContractJsonSerializer json = new DataContractJsonSerializer(typeof(Document));
        public bool Demo { get { return file == null; } }
        public Roster Data { get; private set; }

        public Workspace(string directory)
        {
            if (directory == null)
            {
                Data = new Roster(Student.Samples(), _ => { });
                return;
            }
            Directory.CreateDirectory(directory);
            file = Path.Combine(directory, "students.json");
            try
            {
                lease = new FileStream(Path.Combine(directory, "workspace.lock"), FileMode.OpenOrCreate,
                                       FileAccess.ReadWrite, FileShare.None);
            }
            catch (IOException exc)
            {
                throw new IOException("无法打开数据目录。请确认没有其他窗口正在使用同一份名册。", exc);
            }

            try
            {
                bool existing = File.Exists(file);
                var initial = existing ? Read() : Student.Samples();
                Data = new Roster(initial, Save);
                if (!existing) Save(initial);
            }
            catch
            {
                Dispose();
                throw;
            }
        }

        private List<Student> Read()
        {
            using (var input = File.OpenRead(file))
            {
                if (input.Length > 5 * 1024 * 1024) throw new InvalidDataException("名册文件超过大小限制。");
                var doc = json.ReadObject(input) as Document;
                if (doc == null || doc.Version != 1 || doc.Students == null)
                    throw new InvalidDataException("无法识别名册版本或记录。");
                return doc.Students;
            }
        }

        private void Save(List<Student> rows)
        {
            string temp = file + "." + Guid.NewGuid().ToString("N") + ".tmp";
            try
            {
                using (var output = new FileStream(temp, FileMode.CreateNew, FileAccess.Write))
                {
                    json.WriteObject(output, new Document { Version = 1, Students = rows });
                    output.Flush(true);
                }
                if (File.Exists(file)) File.Replace(temp, file, file + ".bak");
                else File.Move(temp, file);
            }
            finally
            {
                if (File.Exists(temp)) File.Delete(temp);
            }
        }

        public void Dispose()
        {
            if (lease != null) lease.Dispose();
            lease = null;
        }
    }

    public static class Csv
    {
        public const string Header = "学号,姓名,班级,语文,数学,英语,备注,标星";
        public const int MaxCharacters = 512 * 1024;
        public const string Example = Header + "\r\n" +
            "T2001,许景然,软件一班,82,91,85,阅读小组,否\r\n" +
            "T2002,宋安然,软件二班,95,88,,英语待补录,是";

        public static List<Student> Parse(string text, IEnumerable<Student> existing)
        {
            if (String.IsNullOrWhiteSpace(text)) throw new ArgumentException("请先选择文件或粘贴数据。");
            if (text.Length > MaxCharacters) throw new ArgumentException("导入内容超过 512K 字符。");
            var data = new List<Student>();
            var ids = new HashSet<string>(existing.Select(s => s.Id));
            using (var csv = new TextFieldParser(new StringReader(text.TrimStart('\uFEFF'))))
            {
                csv.SetDelimiters(",");
                csv.HasFieldsEnclosedInQuotes = true;
                bool first = true;
                while (!csv.EndOfData)
                {
                    long line = csv.LineNumber;
                    try
                    {
                        var fields = csv.ReadFields();
                        if (fields == null) break;
                        if (first && fields.Length >= 6 && fields.Length <= 8 &&
                            Header.Split(',').Take(fields.Length).SequenceEqual(fields))
                        {
                            first = false;
                            continue;
                        }
                        first = false;
                        if (fields.Length < 6 || fields.Length > 8)
                            throw new ArgumentException("每行需要 6–8 列，请使用英文逗号。");
                        if (fields.Length == 8 && fields[7] != "是" && fields[7] != "否" && fields[7] != "")
                            throw new ArgumentException("标星列请填“是”或“否”。");
                        var row = Student.Create(fields[0], fields[1], fields[2], fields[3], fields[4], fields[5],
                                                 fields.Length >= 7 ? fields[6] : "", fields.Length == 8 && fields[7] == "是");
                        if (!ids.Add(row.Id))
                            throw new ArgumentException("学号 " + row.Id + " 已存在，请换一个学号。");
                        if (ids.Count > Roster.Limit)
                            throw new ArgumentException("含归档在内最多保存 2000 条记录。");
                        data.Add(row);
                    }
                    catch (MalformedLineException)
                    {
                        throw new ArgumentException("第 " + line + " 行的引号或分隔符格式错误。");
                    }
                    catch (ArgumentException ex)
                    {
                        throw new ArgumentException("第 " + line + " 行 · " + ex.Message);
                    }
                }
            }
            if (data.Count == 0) throw new ArgumentException("没有可导入的数据。");
            return data;
        }

        private static string Escape(string value)
        {
            if (value.IndexOfAny(new[] { ',', '"', '\n', '\r' }) < 0) return value;
            return "\"" + value.Replace("\"", "\"\"") + "\"";
        }

        public static string Write(IEnumerable<Student> students)
        {
            var result = new StringBuilder(Header).AppendLine();
            foreach (var row in students)
                result.AppendLine(String.Join(",", new[] { row.Id, row.Name, row.Group, row.Chinese.ToString(),
                   row.Math.ToString(), row.English.ToString(), row.Note, row.Starred ? "是" : "否" }.Select(Escape)));
            return result.ToString();
        }

        public static string ReadFile(string path)
        {
            using (var input = File.OpenRead(path))
            {
                if (input.Length > 4 * MaxCharacters)
                    throw new ArgumentException("所选文件超过 2 MiB。");
                using (var reader = new StreamReader(input, new UTF8Encoding(false, true), true))
                {
                    string content = reader.ReadToEnd();
                    if (content.Length > MaxCharacters) throw new ArgumentException("导入内容超过 512K 字符。");
                    return content;
                }
            }
        }
    }
}
