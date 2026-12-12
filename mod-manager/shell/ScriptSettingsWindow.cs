using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Windows;
using System.Windows.Controls;

namespace WOPModWorkshop
{
    internal sealed class ScriptSettingsWindow : Window
    {
        private readonly string root;
        private readonly TabControl tabs = new TabControl();
        private readonly TextBlock status = new TextBlock { TextWrapping = TextWrapping.Wrap };

        internal ScriptSettingsWindow(Window owner, string gameRoot, Dictionary<string, object> data)
        {
            if (owner != null) Owner = owner;
            root = gameRoot;
            Title = "离线脚本设置";
            Width = 510;
            Height = 620;
            MaxHeight = Math.Max(320, SystemParameters.WorkArea.Height - 48);
            MinWidth = 390;
            MinHeight = 320;
            Background = Theme.Surface;
            Foreground = Theme.Ink;
            WindowStartupLocation = WindowStartupLocation.CenterOwner;

            DockPanel layout = new DockPanel { Margin = new Thickness(16) };
            status.Margin = new Thickness(4, 10, 4, 0);
            status.Foreground = Theme.SecondaryInk;
            status.Text = "设置与游戏内共用。游戏已运行时，请正常退出并重新启动。";
            DockPanel.SetDock(status, Dock.Bottom);
            layout.Children.Add(status);
            layout.Children.Add(tabs);
            Content = layout;
            foreach (Dictionary<string, object> tab in Rows(data, "tabs"))
                AddTab(tab);
        }

        internal int TabCount { get { return tabs.Items.Count; } }

        private void AddTab(Dictionary<string, object> tab)
        {
            StackPanel fields = new StackPanel { Margin = new Thickness(12) };
            TabItem item = new TabItem { Header = tab["title"] };
            tabs.Items.Add(item);
            if (tab.ContainsKey("error"))
            {
                fields.Children.Add(new TextBlock { Text = (string)tab["error"], TextWrapping = TextWrapping.Wrap });
                item.Content = fields;
                return;
            }

            Dictionary<string, Func<object>> readers = new Dictionary<string, Func<object>>();
            Dictionary<string, object> initial = new Dictionary<string, object>();
            foreach (Dictionary<string, object> section in Rows(tab, "sections"))
            {
                fields.Children.Add(new TextBlock {
                    Text = (string)section["title"], FontWeight = FontWeights.SemiBold,
                    Foreground = Theme.Pine, Margin = new Thickness(0, 8, 0, 8)
                });
                foreach (Dictionary<string, object> field in Rows(section, "fields"))
                {
                    string key = (string)field["key"];
                    initial[key] = field["value"];
                    fields.Children.Add(FieldRow(field, readers));
                }
            }

            DockPanel panel = new DockPanel();
            Button save = new Button {
                Content = "保存设置", Padding = new Thickness(16, 5, 16, 5),
                HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(10)
            };
            if (Owner != null && Owner.TryFindResource("PrimaryBtn") is Style)
                save.Style = (Style)Owner.TryFindResource("PrimaryBtn");
            save.Click += delegate { Save(tab, initial, readers); };
            DockPanel.SetDock(save, Dock.Bottom);
            panel.Children.Add(save);
            panel.Children.Add(new ScrollViewer {
                Content = fields, VerticalScrollBarVisibility = ScrollBarVisibility.Auto
            });
            item.Content = panel;
        }

        private static Grid FieldRow(Dictionary<string, object> field, Dictionary<string, Func<object>> readers)
        {
            string key = (string)field["key"];
            string label = (string)field["label"];
            Grid row = new Grid { Margin = new Thickness(0, 0, 0, 7) };
            row.ColumnDefinitions.Add(new ColumnDefinition());
            row.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(150) });
            row.Children.Add(new TextBlock { Text = label, VerticalAlignment = VerticalAlignment.Center, TextWrapping = TextWrapping.Wrap });
            FrameworkElement control;
            if (field.ContainsKey("choices"))
            {
                ComboBox box = new ComboBox { MinHeight = 26 };
                foreach (KeyValuePair<string, object> option in (Dictionary<string, object>)field["choices"])
                {
                    ComboBoxItem item = new ComboBoxItem { Content = option.Key, Tag = option.Value };
                    box.Items.Add(item);
                    if (Equals(option.Value, field["value"])) box.SelectedItem = item;
                }
                readers[key] = delegate { return ((ComboBoxItem)box.SelectedItem).Tag; };
                control = box;
            }
            else
            {
                int min = (int)field["minimum"];
                int max = (int)field["maximum"];
                TextBox box = new TextBox {
                    Text = field["value"].ToString(), MinHeight = 26,
                    ToolTip = string.Format("{0}–{1}", min, max)
                };
                readers[key] = delegate {
                    int number;
                    if (!int.TryParse(box.Text, NumberStyles.Integer, CultureInfo.InvariantCulture, out number)
                        || number < min || number > max)
                        throw new FormatException(string.Format("{0}请输入 {1} 到 {2} 的整数。", label, min, max));
                    return number;
                };
                control = box;
            }
            System.Windows.Automation.AutomationProperties.SetName(control, label);
            Grid.SetColumn(control, 1);
            row.Children.Add(control);
            return row;
        }

        private void Save(Dictionary<string, object> tab, Dictionary<string, object> initial,
                          Dictionary<string, Func<object>> readers)
        {
            try
            {
                Dictionary<string, object> values = new Dictionary<string, object>();
                foreach (KeyValuePair<string, Func<object>> reader in readers)
                {
                    object value = reader.Value();
                    if (!Equals(initial[reader.Key], value)) values[reader.Key] = value;
                }
                if (values.Count == 0)
                {
                    SetStatus("当前设置已保存。", false);
                    return;
                }
                Dictionary<string, object> request = new Dictionary<string, object> {
                    { "id", tab["id"] }, { "token", tab["token"] }, { "values", values }
                };
                EngineResult result = Program.RunEngine(root, "save-script-settings", request, false, null);
                if (!result.Ok)
                {
                    SetStatus(result.Error, true);
                    return;
                }
                tab["token"] = ((Dictionary<string, object>)result.Data["tab"])["token"];
                foreach (KeyValuePair<string, object> entry in values) initial[entry.Key] = entry.Value;
                SetStatus("已保存。下次启动游戏时会读取新设置。", false);
            }
            catch (FormatException error)
            {
                SetStatus(error.Message, true);
            }
        }

        private void SetStatus(string text, bool error)
        {
            status.Foreground = error ? Theme.Crimson : Theme.Pine;
            status.Text = text;
        }

        private static IEnumerable<Dictionary<string, object>> Rows(Dictionary<string, object> data, string key)
        {
            object value;
            if (!data.TryGetValue(key, out value) || !(value is IEnumerable)) yield break;
            foreach (object row in (IEnumerable)value)
                if (row is Dictionary<string, object>) yield return (Dictionary<string, object>)row;
        }
    }
}
