using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

static class Launcher {
    [STAThread]
    static int Main(string[] args) {
        string here = Path.GetDirectoryName(Application.ExecutablePath);
        string pyw = Path.Combine(here, "python", "pythonw.exe");
        string app = Path.Combine(here, "g32_console.py");

        if (!File.Exists(app)) {
            MessageBox.Show("找不到 g32_console.py\n\n" + app,
                "G32 副屏控制台", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        if (!File.Exists(pyw)) {
            MessageBox.Show("找不到内置 Python\n\n" + pyw,
                "G32 副屏控制台", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }

        try {
            var psi = new ProcessStartInfo();
            psi.FileName = pyw;
            string q = "\"" + app + "\"";
            foreach (var a in args)
                q += " " + (a.IndexOf(' ') >= 0 ? "\"" + a + "\"" : a);
            psi.Arguments = q;
            psi.WorkingDirectory = here;
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            Process.Start(psi);
        } catch (Exception e) {
            MessageBox.Show("启动失败：\n" + e.Message,
                "G32 副屏控制台", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        return 0;
    }
}