using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Web.Script.Serialization;
using System.Collections.Generic;
using System.Threading;
using System.Diagnostics;
using System.Xml.Linq;
using System.Security;
using System.Security.Cryptography;
using System.Text;
using Siemens.Engineering;
using Siemens.Engineering.HW;
using Siemens.Engineering.HW.Features;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;
using Siemens.Engineering.SW.Blocks.Interface;
using Siemens.Engineering.SW.ExternalSources;
using Siemens.Engineering.Compiler;
using Siemens.Engineering.Download;
using Siemens.Engineering.Download.Configurations;
using Siemens.Engineering.Online;
using Siemens.Engineering.Online.Configurations;
using Siemens.Engineering.Connection;

// Execute only through the installed local PLCSIM virtual interface.
// Candidates are imported unchanged; snapshots contain native online values.
public static class StandardBridge {
    static string api, resultFile;
    static JavaScriptSerializer json=new JavaScriptSerializer { MaxJsonLength=16777216 };
    static Dictionary<string,object> result=new Dictionary<string,object>();
    static List<object> configurations=new List<object>();
    static List<object> onlineConfigurations=new List<object>();
    static bool verifiedVirtualTarget;
    static bool nativeReadPhase;
    static SecureString fullAccessPassword,masterSecretPassword;
    static string[] sensitiveValues=new string[0];
    [STAThread]
    public static int Main(string[] args) {
        api=args[0];resultFile=args[2];
        AppDomain.CurrentDomain.AssemblyResolve += delegate(object sender,ResolveEventArgs e) {
            string file=Path.Combine(api,new AssemblyName(e.Name).Name+".dll");
            return File.Exists(file)?Assembly.LoadFrom(file):null;
        };
        result["status"]="infrastructure_error";
        result["download_configurations"]=configurations;
        result["online_configurations"]=onlineConfigurations;
        var clock=Stopwatch.StartNew();
        try { Run(json.Deserialize<Dictionary<string,object>>(File.ReadAllText(args[1]))); }
        catch(Exception error) { result["status"]="infrastructure_error";result["error"]=error.ToString(); }
        finally { result["wall_seconds"]=clock.Elapsed.TotalSeconds;Save(); }
        return (string)result["status"]=="infrastructure_error"?1:0;
    }
    static void Save() {
        string serialized=json.Serialize(result);
        foreach(string secret in sensitiveValues)serialized=serialized.Replace(secret,"[REDACTED]");
        File.WriteAllText(resultFile,serialized);
    }
    static SecureString Secure(string value) {
        var password=new SecureString();foreach(char c in value)password.AppendChar(c);password.MakeReadOnly();return password;
    }
    static void Credentials(Dictionary<string,object> request) {
        if(!request.ContainsKey("credentials_file"))return;
        byte[] plaintext=ProtectedData.Unprotect(File.ReadAllBytes((string)request["credentials_file"]),null,DataProtectionScope.CurrentUser);
        var credentials=json.Deserialize<Dictionary<string,string>>(Encoding.UTF8.GetString(plaintext));
        sensitiveValues=new[]{credentials["full_access"],credentials["master_secret"]};
        fullAccessPassword=Secure(sensitiveValues[0]);masterSecretPassword=Secure(sensitiveValues[1]);
        Array.Clear(plaintext,0,plaintext.Length);
    }
    static void Phase(string value) { result["phase"]=value;Save();Console.WriteLine(value); }
    static DeviceItem Find(DeviceItem item) {
        var container=item.GetService<SoftwareContainer>();
        if(container!=null && container.Software is PlcSoftware)return item;
        foreach(DeviceItem child in item.DeviceItems) { var found=Find(child);if(found!=null)return found; }
        return null;
    }
    static void DescribeNetworks(DeviceItem item,List<object> rows) {
        var network=item.GetService<NetworkInterface>();
        if(network!=null)foreach(Node node in network.Nodes) {
            try { rows.Add(new {item=item.Name,node=node.Name,address=node.GetAttribute("Address"),subnetmask=node.GetAttribute("SubnetMask")}); }
            catch(Exception error) { rows.Add(new {item=item.Name,node=node.Name,error=error.Message}); }
        }
        foreach(DeviceItem child in item.DeviceItems)DescribeNetworks(child,rows);
    }
    static List<object> CompileMessages(CompilerResultMessageComposition source) {
        var rows=new List<object>();
        foreach(var m in source)rows.Add(new {state=m.State.ToString(),text=m.Description,path=m.Path,errors=m.ErrorCount,messages=CompileMessages(m.Messages)});
        return rows;
    }
    static List<object> DownloadMessages(DownloadResultMessageComposition source) {
        var rows=new List<object>();
        foreach(var m in source)rows.Add(new {state=m.State.ToString(),text=m.Message,errors=m.ErrorCount,messages=DownloadMessages(m.Messages)});
        return rows;
    }
    static ConfigurationPcInterface VirtualInterface(ConnectionConfiguration config) {
        var pcs=config.Modes.Where(m=>m.Name=="PN/IE").SelectMany(m=>m.PcInterfaces)
            .Where(p=>p.Name.Equals("PLCSIM",StringComparison.OrdinalIgnoreCase)).ToArray();
        if(pcs.Length!=1)throw new InvalidOperationException("Expected exactly one local PLCSIM interface.");
        return pcs[0];
    }
    static ConfigurationTargetInterface VirtualTarget(ConfigurationPcInterface pc) {
        if(pc.TargetInterfaces.Count!=1)throw new InvalidOperationException("Virtual target interface is ambiguous.");
        return pc.TargetInterfaces[0];
    }
    static void ConfigureDownload(DownloadConfiguration configuration) {
        configurations.Add(new {type=configuration.GetType().FullName,message=configuration.Message});
        Save();
        if(configuration is StopModules) ((StopModules)configuration).CurrentSelection=StopModulesSelections.StopAll;
        else if(configuration is StartModules) ((StartModules)configuration).CurrentSelection=StartModulesSelections.StartModule;
        else if(configuration is DifferentTargetConfiguration) ((DifferentTargetConfiguration)configuration).CurrentSelection=DifferentTargetConfigurationSelections.AcceptAll;
        else if(configuration is OverwriteSystemData) ((OverwriteSystemData)configuration).CurrentSelection=OverwriteSystemDataSelections.Overwrite;
        else if(configuration is OverwriteOnMemoryCard) ((OverwriteOnMemoryCard)configuration).CurrentSelection=OverwriteOnMemoryCardSelections.Load;
        else if(configuration is DataBlockReinitialization) ((DataBlockReinitialization)configuration).CurrentSelection=DataBlockReinitializationSelections.StopPlcAndReinitialize;
        else if(configuration is DataBlockReinitializationOrKeepActualValues) ((DataBlockReinitializationOrKeepActualValues)configuration).CurrentSelection=DataBlockReinitializationOrKeepActualValuesSelections.StopPlcAndReinitialize;
        else if(configuration is PlcMasterSecretPassword && masterSecretPassword!=null) ((PlcMasterSecretPassword)configuration).SetPassword(masterSecretPassword);
        else if(configuration is ModuleWriteAccessPassword && fullAccessPassword!=null) ((ModuleWriteAccessPassword)configuration).SetPassword(fullAccessPassword);
        else if(configuration is ModuleReadAccessPassword && fullAccessPassword!=null) ((ModuleReadAccessPassword)configuration).SetPassword(fullAccessPassword);
        else if(configuration is ProtectionLevelChanged) ((ProtectionLevelChanged)configuration).CurrentSelection=ProtectionLevelChangedSelections.ContinueDownloading;
        else if(configuration is CheckBeforeDownload) ((CheckBeforeDownload)configuration).Checked=true;
        else if(configuration is ConsistentBlocksDownload) ((ConsistentBlocksDownload)configuration).CurrentSelection=ConsistentBlocksDownloadSelections.ConsistentDownload;
        else if(configuration is AlarmTextLibrariesDownload) ((AlarmTextLibrariesDownload)configuration).CurrentSelection=AlarmTextLibrariesDownloadSelections.ConsistentDownload;
        else throw new InvalidOperationException("Unqualified download configuration: "+configuration.GetType().FullName);
    }
    static void ConfigureOnline(OnlineConfiguration configuration) {
        onlineConfigurations.Add(new {type=configuration.GetType().FullName});Save();
        var tls=configuration as TlsVerificationConfiguration;
        if(!verifiedVirtualTarget)
            throw new InvalidOperationException("Online confirmation is outside the verified local virtual target.");
        if(tls!=null) {
            onlineConfigurations.Add(new {type=configuration.GetType().FullName,plc_name=tls.PlcName,verification=tls.VerificationInfo});Save();
            tls.CurrentSelection=TlsVerificationConfigurationSelection.Trusted;return;
        }
        var password=configuration as OnlinePasswordConfiguration;
        if(password!=null && fullAccessPassword!=null) { password.SetPassword(fullAccessPassword);return; }
        var authentication=configuration as OnlineAuthenticationConfiguration;
        if(authentication!=null && fullAccessPassword!=null) {
            var types=authentication.GetSupportedAuthenticationTypes().Select(t=>t.CurrentUserType).ToArray();
            onlineConfigurations.Add(new {supported_authentication=types.Select(t=>t.ToString()).ToArray()});Save();
            // Legacy download access passwords are supplied by the download
            // delegate. Do not replace that path with an anonymous read login.
            if(!nativeReadPhase)return;
            if(types.Contains(UserType.PasswordOnly)) {
                authentication.OnlineCredentials.Type=UserType.PasswordOnly;
                authentication.OnlineCredentials.SetPassword(fullAccessPassword);return;
            }
            if(types.Contains(UserType.AnonymousUser)) {
                authentication.OnlineCredentials.Type=UserType.AnonymousUser;return;
            }
        }
        throw new InvalidOperationException("Unqualified online configuration: "+configuration.GetType().FullName);
    }
    static string MemberValue(XDocument document,string name) {
        var values=document.Descendants().Where(e=>e.Name.LocalName=="Value" && (string)e.Attribute("Path")==name).ToArray();
        if(values.Length!=1)throw new InvalidOperationException("Snapshot has no unique actual observation: "+name);
        return values[0].Value;
    }
    [MethodImpl(MethodImplOptions.NoInlining)]
    static void Run(Dictionary<string,object> request) {
        Credentials(request);
        Phase("starting_portal");
        bool showUi=request.ContainsKey("show_ui") && Convert.ToBoolean(request["show_ui"]);
        using(var portal=new TiaPortal(showUi?TiaPortalMode.WithUserInterface:TiaPortalMode.WithoutUserInterface)) {
            result["portal_pid"]=portal.GetCurrentProcess().Id;
            Phase("opening_template");
            var project=portal.Projects.Open(new FileInfo((string)request["template"]));
            try {
                project.SaveAs(new DirectoryInfo((string)request["project_directory"]));
                result["project"]=project.Path.FullName;
                DeviceItem cpu=null;
                foreach(Device device in project.Devices)foreach(DeviceItem item in device.DeviceItems) {
                    var found=Find(item);if(found!=null)cpu=found;
                }
                if(cpu==null)throw new InvalidOperationException("No PLC in test project.");
                var plc=(PlcSoftware)cpu.GetService<SoftwareContainer>().Software;
                var networks=new List<object>();DescribeNetworks(cpu,networks);result["offline_networks"]=networks;
                cpu.SetAttribute("CycleEnableMinimumCycleTime",true);
                cpu.SetAttribute("CycleMinimumCycleTime",(UInt64)10);
                result["minimum_cycle_time_ms"]=cpu.GetAttribute("CycleMinimumCycleTime");
                var simulation=project.GetService<PlcSimulationSettingsProvider>();
                if(simulation==null)throw new InvalidOperationException("Project simulation settings service is unavailable.");
                simulation.IsSimulationDuringBlockCompilationEnabled=true;
                result["simulation_support_enabled"]=simulation.IsSimulationDuringBlockCompilationEnabled;
                if(request.ContainsKey("configure_test_credentials") && Convert.ToBoolean(request["configure_test_credentials"])) {
                    if(fullAccessPassword==null || masterSecretPassword==null)throw new InvalidOperationException("Local test credentials were not supplied.");
                    var access=cpu.GetService<PlcAccessLevelProvider>();
                    var master=cpu.GetService<PlcMasterSecretConfigurator>();
                    result["access_level"]=access.PlcProtectionAccessLevel.ToString();
                    result["master_secret_before"]=master.MasterSecretConfiguration.ToString();
                    if(request.ContainsKey("anonymous_local_test_access") && Convert.ToBoolean(request["anonymous_local_test_access"]))
                        access.PlcProtectionAccessLevel=PlcProtectionAccessLevel.FullAccess;
                    else if(access.PlcProtectionAccessLevel!=PlcProtectionAccessLevel.FullAccess)
                        access.SetPassword(PlcProtectionAccessLevel.FullAccess,fullAccessPassword);
                    result["configured_access_level"]=access.PlcProtectionAccessLevel.ToString();
                    if(master.MasterSecretConfiguration==MasterSecretConfiguration.None || master.MasterSecretConfiguration==MasterSecretConfiguration.WithoutPassword)
                        master.Protect(masterSecretPassword);
                    result["master_secret_after"]=master.MasterSecretConfiguration.ToString();
                    result["test_credential_storage"]="Windows CurrentUser DPAPI; plaintext excluded from evidence";
                }
                Phase("compiling_hardware");
                var hardware=cpu.GetService<ICompilable>().Compile();
                result["hardware_messages"]=CompileMessages(hardware.Messages);
                result["hardware_errors"]=hardware.ErrorCount;
                result["hardware_warnings"]=hardware.WarningCount;
                if(hardware.ErrorCount!=0) {
                    result["error"]="Native hardware configuration compilation failed before candidate import.";
                    project.Save();return;
                }
                Phase("importing_test_source");
                var source=plc.ExternalSourceGroup.ExternalSources.CreateFromFile("FunctionalTests",(string)request["source"]);
                try {
                    var generated=source.GenerateBlocksFromSource(GenerateBlockOption.KeepOnError);
                    result["generated_objects"]=generated.Count;
                } catch(EngineeringException error) {
                    if(error is EngineeringSecurityException || error is LicenseNotFoundException)throw;
                    result["generation_error"]=error.ToString();
                    result["status"]="harness_compile_error";project.Save();return;
                }
                Phase("compiling_test_host");
                var compilation=plc.GetService<ICompilable>().Compile();
                result["compiler_messages"]=CompileMessages(compilation.Messages);
                result["compiler_errors"]=compilation.ErrorCount;
                result["compiler_warnings"]=compilation.WarningCount;
                if(compilation.ErrorCount!=0) { result["status"]="harness_compile_error";return; }
                if(Convert.ToInt32(result["generated_objects"])!=Convert.ToInt32(request["expected_generated_objects"]))
                    throw new InvalidOperationException("Generated-object count differs from complete test plan.");
                project.Save();
                var provider=cpu.GetService<DownloadProvider>();
                var pc=VirtualInterface(provider.Configuration);
                Phase("discovering_virtual_cpu");
                var devices=pc.GetAccessibleDevices();
                result["virtual_devices"]=devices.Select(d=>new {name=d.Name,address=d.Address,series=d.DeviceSeries}).ToArray();
                if(devices.Count!=1)throw new InvalidOperationException("Expected one accessible local virtual CPU before download.");
                string expectedName=(string)request["discovered_device_name"];
                if(!devices[0].Name.Equals(expectedName,StringComparison.OrdinalIgnoreCase))
                    throw new InvalidOperationException("Accessible virtual CPU name differs from the observed test instance.");
                var target=VirtualTarget(pc);
                string address=(string)request["virtual_cpu_address"];
                if(devices[0].Address!=(string)request["discovered_device_address"])
                    throw new InvalidOperationException("Virtual target discovery differs from the qualified observation.");
                if(address!="192.168.0.1")throw new InvalidOperationException("Only the observed local test CPU address is qualified.");
                verifiedVirtualTarget=true;
                var online=cpu.GetService<OnlineProvider>();
                online.Configuration.OnlineLegitimation+=ConfigureOnline;
                var onlineTarget=VirtualTarget(VirtualInterface(online.Configuration));
                result["online_configuration_applied"]=online.Configuration.ApplyConfiguration(onlineTarget);
                if(request.ContainsKey("check_online_before_download") && Convert.ToBoolean(request["check_online_before_download"])) {
                    Phase("checking_virtual_online_connection");
                    try { result["pre_download_online_state"]=online.GoOnline().ToString(); }
                    catch(Exception error) { result["pre_download_online_error"]=error.ToString(); }
                    finally { online.GoOffline(); }
                }
                var configurationAddress=target.Addresses.Find(address)??target.Addresses.Create(address);
                result["configuration_applied"]=provider.Configuration.ApplyConfiguration(target);
                result["connection_configured"]=provider.Configuration.IsConfigured;
                result["legacy_communication_enabled"]=provider.Configuration.EnableLegacyCommunication;
                result["download_target"]=new {pc_interface=pc.Name,number=pc.Number,target=target.Name,address=address,name=expectedName};
                Phase("downloading_to_virtual_cpu");
                string route=request.ContainsKey("download_route")?(string)request["download_route"]:"explicit_address";
                result["download_route"]=route;
                DownloadResult download;
                if(route=="project_address")
                    download=provider.Download(target,ConfigureDownload,ConfigureDownload,DownloadOptions.Hardware|DownloadOptions.Software);
                else if(route=="configuration_address")
                    download=provider.Download(configurationAddress,ConfigureDownload,ConfigureDownload,DownloadOptions.Hardware|DownloadOptions.Software);
                else if(route=="explicit_address")
                    download=provider.Download(target,configurationAddress,ConfigureDownload,ConfigureDownload,DownloadOptions.Hardware|DownloadOptions.Software);
                else throw new InvalidOperationException("Unqualified virtual download route.");
                result["download_messages"]=DownloadMessages(download.Messages);
                result["download_errors"]=download.ErrorCount;
                if(download.ErrorCount!=0)throw new InvalidOperationException("Native virtual download returned errors.");
                Phase("going_online");
                nativeReadPhase=true;
                result["online_configuration_applied"]=online.Configuration.ApplyConfiguration(onlineTarget);
                result["online_state"]=online.GoOnline().ToString();
                if(online.State!=OnlineState.Online)throw new InvalidOperationException("PLC did not become online.");
                try {
                    var block=(DataBlock)plc.BlockGroup.Blocks.Find("PLC_MAS_TestDB");
                    var values=block.Interface.GetService<ValueService>();
                    string folder=Path.GetDirectoryName(resultFile);
                    var timeout=Stopwatch.StartNew();
                    int count=0;
                    Phase("waiting_for_native_test_completion");
                    while(timeout.Elapsed.TotalSeconds<Convert.ToDouble(request["runtime_timeout_seconds"])) {
                        values.CreateSnapshot();
                        var snapshot=values.GetService<InterfaceSnapshot>();
                        string path=Path.Combine(folder,"snapshot-"+(count++).ToString("D04")+".xml");
                        snapshot.Export(new FileInfo(path),ExportOptions.WithReadOnly);
                        var document=XDocument.Load(path);
                        string done=MemberValue(document,"testDone");
                        result["last_snapshot"]=path;
                        result["observed_tick"]=MemberValue(document,"testTick");
                        Save();
                        if(done.Equals("TRUE",StringComparison.OrdinalIgnoreCase)) {
                            result["status"]="completed";result["snapshot_count"]=count;Phase("completed");return;
                        }
                        Thread.Sleep(1000);
                    }
                    throw new TimeoutException("Native test host did not complete before its timeout.");
                } finally { online.GoOffline();project.Save(); }
            } catch(Exception error) {
                if(showUi && request.ContainsKey("diagnostic_hold_seconds")) {
                    result["error"]=error.ToString();Phase("awaiting_manual_diagnostic");
                    Thread.Sleep(Math.Min(600,Convert.ToInt32(request["diagnostic_hold_seconds"]))*1000);
                }
                throw;
            } finally { project.Close(); }
        }
    }
}
