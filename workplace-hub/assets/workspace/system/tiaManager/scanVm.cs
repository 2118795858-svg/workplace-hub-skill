// Offline inventory. No TIA connection or project writes.
using System;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;
using System.Xml;
using System.IO.Compression;
class ScanVm {
    static Regex apExt=new Regex(@"\.ap\d{1,2}(_\d+)?$",RegexOptions.IgnoreCase);
    static Regex zapExt=new Regex(@"\.zap\d{1,2}(_\d+)?$",RegexOptions.IgnoreCase);
    static HashSet<string> skip=new HashSet<string>(new []{
       "Windows","Program Files","Program Files (x86)","ProgramData","$Recycle.Bin",
       "System Volume Information","AppData","Recovery","PerfLogs",".git","node_modules","Windows.old"
    },StringComparer.OrdinalIgnoreCase);
    static List<object> rows=new List<object>();
    static int errors=0,folders=0;
    static string Hash(Stream f) {
        using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(f)).Replace("-","").ToLowerInvariant();
    }
    static bool Link(string path){return (File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0;}
    static FileStream Read(string path){
        if(Link(path))throw new IOException();
        return new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete);
    }
    static string Digest(string p) {
        DateTime stamp=File.GetLastWriteTimeUtc(p);
        string digest;
        using(var stream=Read(p))digest=Hash(stream);
        if(File.GetLastWriteTimeUtc(p)!=stamp)throw new IOException();
        return digest;
    }
    static string Name(Stream stream) {
        var settings=new XmlReaderSettings{DtdProcessing=DtdProcessing.Prohibit,XmlResolver=null,MaxCharactersInDocument=4000000};
        using(var reader=XmlReader.Create(stream,settings)){
            reader.MoveToContent();
            return reader.GetAttribute("Name")??"";
        }
    }
    static void Inspect(string path) {
        bool zap=zapExt.IsMatch(path);
        if(!zap && !apExt.IsMatch(path))return;
        string ap="",data="",package="",name="",warning="",modified="";
        try {
            DateTime stamp=File.GetLastWriteTimeUtc(path);
            modified=stamp.ToString("o");
            if(zap){
                package=Digest(path);
                using(var file=Read(path))
                using(var zip=new ZipArchive(file,ZipArchiveMode.Read)){
                    ZipArchiveEntry item=null;
                    foreach(var e in zip.Entries)if(apExt.IsMatch(e.FullName)){
                        if(item!=null)throw new InvalidDataException();
                        item=e;
                    }
                    if(item==null || item.Length>4000000)throw new InvalidDataException();
                    using(var f=item.Open())ap=Hash(f);
                    using(var f=item.Open())name=Name(f);
                    var plf=zip.GetEntry(item.FullName.Substring(0,item.FullName.Length-item.Name.Length)+"System/PEData.plf");
                    if(plf!=null && plf.Length<=2147483648L)using(var f=plf.Open())data=Hash(f);
                }
            }else{
                ap=Digest(path);
                using(var f=Read(path))name=Name(f);
                string sys=Path.Combine(Path.GetDirectoryName(path),"System");
                string plf=Path.Combine(sys,"PEData.plf");
                if(Directory.Exists(sys)&&!Link(sys)&&File.Exists(plf))data=Digest(plf);
            }
            if(File.GetLastWriteTimeUtc(path)!=stamp){data=ap=package="";warning="changed";}
            if(data==""&&warning=="")warning="noDataHash";
        }catch(Exception ex){warning=ex.GetType().Name;data="";}
        rows.Add(new {path,name,modified,ap,data,package,warning});
        Console.WriteLine("  {0}   {1}",Path.GetFileName(path),warning);
    }
    static void Walk(string root) {
        var stack=new Stack<string>();
        stack.Push(root);
        while(stack.Count>0) {
            string dir=stack.Pop();
            try {
                if(Link(dir))continue;
                folders++;
                foreach(string f in Directory.GetFiles(dir))Inspect(f);
                foreach(string child in Directory.GetDirectories(dir))
                    if(!skip.Contains(Path.GetFileName(child)))stack.Push(child);
            }catch(Exception){errors++;}
        }
    }
    static int Main(string[] args){
        try{
            var roots=new List<string>();
            
            if(args.Length!=2 || !Directory.Exists(args[0]))return 2;
            string here=Path.GetFullPath(args[1]);
            roots.Add(Path.GetFullPath(args[0]));
            Console.WriteLine("仅扫描指定目录，清单含机器名、项目路径及校验值。");
            foreach(string r in roots){Console.WriteLine("正在读取 "+r);Walk(r);}
            string dest=Path.Combine(here,"incoming");
            Directory.CreateDirectory(dest);
            string output=Path.Combine(dest,"vm_"+DateTime.UtcNow.ToString("yyyyMMdd_HHmmss_fff")+"_"+Guid.NewGuid().ToString("N").Substring(0,6)+".json");
            string json=new JavaScriptSerializer{MaxJsonLength=64*1024*1024}.Serialize(
                new {schema=1,computer=Environment.MachineName,utc=DateTime.UtcNow.ToString("o"),roots,folders,errors,rows});
            using(var w=new StreamWriter(new FileStream(output+".part",FileMode.CreateNew),new UTF8Encoding(false)))w.Write(json);
            File.Move(output+".part",output);
            Console.WriteLine("盘点完成，找到 {0} 项，未能完整读取的目录 {1} 个。",rows.Count,errors);
            Console.WriteLine("清单已保存 "+output);
            return 0;
        }catch(Exception ex){Console.WriteLine(ex.Message);return 1;}
    }
}
