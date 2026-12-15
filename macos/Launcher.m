#import <Cocoa/Cocoa.h>

// The app owns one local server. Reopening the same .app reuses its URL.
@interface Launcher : NSObject <NSApplicationDelegate>
@property(nonatomic, strong) NSTask *service;
@property(nonatomic, strong) NSURL *dashboard;
@property(nonatomic) BOOL stopping;
@end

@implementation Launcher

- (void)fail:(NSString *)reason {
    if (self.stopping) return;
    self.stopping = YES;
    NSAlert *alert = [NSAlert new];
    alert.messageText = @"无法打开 Codex 上下文洞察";
    alert.informativeText = reason;
    [alert addButtonWithTitle:@"好"];
    [NSApp activateIgnoringOtherApps:YES];
    [alert runModal];
    [NSApp terminate:nil];
}

- (void)openDashboard {
    if (self.dashboard && ![NSWorkspace.sharedWorkspace openURL:self.dashboard]) {
        [self fail:@"无法启动浏览器，请检查 macOS 的默认网页浏览器设置。"];
    }
}

- (NSMenu *)dashboardMenu {
    NSMenu *menu = [[NSMenu alloc] initWithTitle:@"Codex 上下文洞察"];
    NSMenuItem *open = [menu addItemWithTitle:@"打开上下文洞察网页"
                                      action:@selector(openOrStart:) keyEquivalent:@""];
    open.target = self;
    return menu;
}

- (NSMenu *)applicationDockMenu:(NSApplication *)sender {
    return [self dashboardMenu];
}

- (void)applicationDidFinishLaunching:(NSNotification *)notification {
    NSMenu *bar = [NSMenu new];
    NSMenuItem *appMenu = [bar addItemWithTitle:@"Codex 上下文洞察" action:nil keyEquivalent:@""];
    appMenu.submenu = [self dashboardMenu];
    [appMenu.submenu addItem:NSMenuItem.separatorItem];
    [appMenu.submenu addItemWithTitle:@"退出 Codex 上下文洞察" action:@selector(terminate:) keyEquivalent:@"q"];
    NSApp.mainMenu = bar;
    [self openOrStart:nil];
}

- (void)openOrStart:(id)sender {
    if (self.stopping) return;
    if (self.service.running) {
        // Until the readiness line arrives, the pending launch owns the open.
        if (self.dashboard) [self openDashboard];
        return;
    }
    self.dashboard = nil;
    NSString *root = NSBundle.mainBundle.resourcePath;
    NSString *script = [root stringByAppendingPathComponent:@"scripts/insights.py"];
    NSString *python = nil;
    for (NSString *candidate in @[@"/usr/bin/python3", @"/opt/homebrew/bin/python3",
                                  @"/usr/local/bin/python3", @"/opt/local/bin/python3"]) {
        if ([NSFileManager.defaultManager isExecutableFileAtPath:candidate]) {
            python = candidate;
            break;
        }
    }
    if (!python) {
        [self fail:@"需要 Python 3.9 或更高版本，请安装后重新打开。"];
        return;
    }
    NSTask *task = [NSTask new];
    task.executableURL = [NSURL fileURLWithPath:python];
    // Ignore Python environment overrides and user packages. Force the overview
    // to stay independent of any Codex thread that launched this app.
    task.arguments = @[@"-E", @"-s", @"-B", script, @"serve", @"--thread", @"", @"--view", @"overview"];
    task.currentDirectoryURL = [NSURL fileURLWithPath:root isDirectory:YES];
    NSPipe *ready = [NSPipe pipe];
    task.standardOutput = ready;
    task.standardError = NSFileHandle.fileHandleWithNullDevice;
    task.standardInput = NSFileHandle.fileHandleWithNullDevice;
    self.service = task;
    NSError *err = nil;
    if (![task launchAndReturnError:&err]) {
        [self fail:err.localizedDescription];
        return;
    }
    // serve flushes a single line only after binding the loopback socket.
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        NSData *first = ready.fileHandleForReading.availableData;
        NSString *line = [[NSString alloc] initWithData:first encoding:NSUTF8StringEncoding];
        NSString *address = [line stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
        NSURL *url = [NSURL URLWithString:address ?: @""];
        dispatch_async(dispatch_get_main_queue(), ^{
            if (self.stopping || self.service != task) return;
            if (![url.scheme isEqualToString:@"http"] || ![url.host isEqualToString:@"127.0.0.1"]
                || url.port.intValue <= 0 || url.port.intValue > 65535 || url.user || url.password) {
                [self fail:@"本机面板没有启动。请确认已在本机使用过 Codex，且可以读取 ~/.codex/sessions。"];
                return;
            }
            self.dashboard = url;
            [self openDashboard];
        });
        [task waitUntilExit];
        dispatch_async(dispatch_get_main_queue(), ^{
            if (self.stopping || self.service != task) return;
            // Idle timeout releases the server, while the Dock entry stays available.
            self.service = nil;
            self.dashboard = nil;
            if (task.terminationStatus != 0) [self fail:@"本机服务意外停止，请重新打开应用。"];
        });
    });
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 20 * NSEC_PER_SEC), dispatch_get_main_queue(), ^{
        if (!self.stopping && self.service == task && !self.dashboard) {
            [self fail:@"启动本机面板超时，请重新打开应用。"];
        }
    });
}

- (BOOL)applicationShouldHandleReopen:(NSApplication *)sender hasVisibleWindows:(BOOL)flag {
    [self openOrStart:sender];
    return NO;
}

- (void)applicationWillTerminate:(NSNotification *)notification {
    self.stopping = YES;
    if (self.service.running) [self.service terminate];
}
@end

int main(void) {
    @autoreleasepool {
        NSApplication *app = [NSApplication sharedApplication];
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        __attribute__((objc_precise_lifetime)) Launcher *delegate = [Launcher new];
        app.delegate = delegate;
        [app run];
        app.delegate = nil;
    }
    return 0;
}
