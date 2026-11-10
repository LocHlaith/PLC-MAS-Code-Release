using System;
using System.IO;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Web.Script.Serialization;
using System.Collections.Generic;
using System.Diagnostics;
using Siemens.Engineering;
using Siemens.Engineering.HW;
using Siemens.Engineering.HW.Features;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.ExternalSources;
using Siemens.Engineering.Compiler;

// Local offline engineering bridge; never opens an online connection or downloads.
public static class Bridge
{
    static string api;
    static string resultFile;
    static JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = 16777216 };
    static Dictionary<string, object> result = new Dictionary<string, object>();

    public static int Main(string[] args)
    {
        api = args[0]; resultFile = args[2];
        AppDomain.CurrentDomain.AssemblyResolve += delegate(object sender, ResolveEventArgs e) {
            string file = Path.Combine(api, new AssemblyName(e.Name).Name + ".dll");
            return File.Exists(file) ? Assembly.LoadFrom(file) : null;
        };
        var clock = Stopwatch.StartNew();
        result["status"] = "infrastructure_error";
        result["messages"] = new List<object>();
        try { Run(json.Deserialize<Dictionary<string, object>>(File.ReadAllText(args[1]))); }
        catch (Exception e) { result["error"] = e.ToString(); result["exception_type"] = e.GetType().FullName; }
        finally { result["elapsed_seconds"] = clock.Elapsed.TotalSeconds; SaveResult(); }
        return (string)result["status"] == "infrastructure_error" ? 1 : 0;
    }

    static void SaveResult() { File.WriteAllText(resultFile, json.Serialize(result)); }
    static void Phase(string phase) { result["phase"] = phase; SaveResult(); Console.WriteLine(phase); }

    static PlcSoftware FindSoftware(DeviceItem item)
    {
        var container = item.GetService<SoftwareContainer>();
        if (container != null && container.Software is PlcSoftware) return (PlcSoftware)container.Software;
        foreach (DeviceItem child in item.DeviceItems) { var plc = FindSoftware(child); if (plc != null) return plc; }
        return null;
    }

    static PlcSoftware FindSoftware(Project project)
    {
        foreach (Device device in project.Devices)
            foreach (DeviceItem item in device.DeviceItems) { var plc = FindSoftware(item); if (plc != null) return plc; }
        throw new InvalidOperationException("Project contains no PLC software.");
    }

    static List<object> Messages(CompilerResultMessageComposition messages)
    {
        var rows = new List<object>();
        foreach (CompilerResultMessage message in messages) {
            rows.Add(new Dictionary<string, object> {
                {"severity", message.State.ToString()}, {"text", message.Description},
                {"path", message.Path}, {"error_count", message.ErrorCount},
                {"warning_count", message.WarningCount}, {"messages", Messages(message.Messages)} });
        }
        return rows;
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    static void Run(Dictionary<string, object> request)
    {
        Phase("starting_portal");
        using (var portal = new TiaPortal(TiaPortalMode.WithoutUserInterface)) {
            result["portal_pid"] = portal.GetCurrentProcess().Id;
            Project project = null;
            try {
                string mode = (string)request["mode"];
                if (mode == "prepare") {
                    Phase("creating_template");
                    string folder = (string)request["directory"];
                    Directory.CreateDirectory(folder);
                    project = portal.Projects.Create(new DirectoryInfo(folder), (string)request["name"]);
                    project.Devices.CreateWithItem((string)request["cpu"], "PLC_1", "PLC_Station");
                    result["cpu"] = request["cpu"];
                } else {
                    Phase("opening_template");
                    project = portal.Projects.Open(new FileInfo((string)request["template"]));
                    Phase("saving_candidate");
                    project.SaveAs(new DirectoryInfo((string)request["project_directory"]));
                }
                var plc = FindSoftware(project);
                result["plc_name"] = plc.Name;
                result["project"] = project.Path.FullName;
                if (mode != "prepare") {
                    Phase("importing_source");
                    var source = plc.ExternalSourceGroup.ExternalSources.CreateFromFile("Candidate", (string)request["source"]);
                    Phase("generating_blocks");
                    try {
                        var generated = source.GenerateBlocksFromSource(GenerateBlockOption.KeepOnError);
                        result["generated_objects"] = generated.Count;
                    } catch (EngineeringException error) {
                        // A source rejection is a candidate failure, not a license/access failure.
                        if (error is EngineeringSecurityException || error is LicenseNotFoundException) throw;
                        result["generation_error"] = error.ToString();
                        project.Save();
                        result["status"] = "compile_error";
                        result["error_count"] = 1;
                        return;
                    }
                }
                Phase("compiling");
                var compilation = plc.GetService<ICompilable>().Compile();
                result["error_count"] = compilation.ErrorCount;
                result["warning_count"] = compilation.WarningCount;
                result["compiler_state"] = compilation.State.ToString();
                result["messages"] = Messages(compilation.Messages);
                bool generatedEmpty = mode != "prepare" && Convert.ToInt32(result["generated_objects"]) == 0;
                result["status"] = compilation.ErrorCount == 0 && !generatedEmpty ? "pass" : "compile_error";
                project.Save();
                Phase("completed");
            } finally { if (project != null) project.Close(); }
        }
    }
}
