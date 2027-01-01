// Copyright 2027 S2Arm contributors
// SPDX-License-Identifier: Apache-2.0
#import <Foundation/Foundation.h>
#include <sys/file.h>
#include <unistd.h>
#include <errno.h>

static NSString *join(NSString *base, NSString *sub) {
    return [base stringByAppendingPathComponent:sub];
}
static void ensure(NSString *p) {
    NSError *e=nil;
    if (![[NSFileManager defaultManager] createDirectoryAtPath:p withIntermediateDirectories:YES
           attributes:@{NSFilePosixPermissions:@0700} error:&e]) {
        NSLog(@"%@",e); exit(73);
    }
}
int main(int argc, char **argv) {
    @autoreleasepool {
        NSBundle *b=NSBundle.mainBundle;
        NSString *idn=b.infoDictionary[@"OfflineID"], *name=b.infoDictionary[@"CFBundleName"];
        NSString *image=join(b.resourcePath,@"image");
        NSString *exe=join(b.bundlePath,@"Contents/Helpers/S2ArmGame.app/Contents/MacOS/s2arm-host");
        NSString *base=join(NSHomeDirectory(),@"Library/Application Support/S2ArmOffline");
        NSString *root=join(base,idn);
        BOOL test=argc==3 && !strcmp(argv[1],"--probe");
        if (test) {
            NSUUID *run=[[NSUUID alloc] initWithUUIDString:@(argv[2])];
            if (!run) return 64;
            root=join(join(root,@"runs"),run.UUIDString);
        }
        ensure(root);
        int lock=open(join(root,@"active.lock").fileSystemRepresentation,O_CREAT|O_RDWR|O_NOFOLLOW,0600);
        if (lock<0 || flock(lock,LOCK_EX|LOCK_NB)) return 75;
        // Keep the lock in this parent until the actual host has exited.
        NSString *data=join(root,@"data"), *docs=join(root,@"temp");
        for (NSString *s in @[@"saves",@"SaveData"]) ensure(join(data,s));
        ensure(docs);
        NSMutableDictionary *env=[NSMutableDictionary dictionaryWithDictionary:@{
            @"HOME":NSHomeDirectory(),@"PATH":@"/usr/bin:/bin:/usr/sbin:/sbin",
            @"TMPDIR":NSTemporaryDirectory(),@"USER":NSUserName(),@"LANG":@"en_US.UTF-8",
            @"S2A_GAME_DATA":image,@"S2A_GAME_NAME":name,@"S2A_GAME_ID":idn,
            @"S2A_RYU_DATA":join(data,@"saves"),@"S2A_SAVE_FOLDER":join(data,@"SaveData"),
            @"S2A_DOCS":docs,@"S2A_PLAYTIME":join(data,@"playtime.json"),
            @"S2A_SNAPSHOT_DIR":join(root,@"snapshot"),@"S2A_CHEATS_DIR":join(root,@"cheats"),
            @"S2A_MODS_DIR":join(root,@"mods"),@"S2A_MACRO_DUMP":join(root,@"cache/macros"),
            @"NXGAL_SHADER_CACHE_DIR":join(root,@"cache/shaders"),@"NXGAL_PSO_DEV_DIR":join(root,@"cache/pso"),
            @"S2A_USB_PRO_RUMBLE":@"1",@"S2A_IPHONE_VA":@"0",@"S2A_AUTOPLAY":@"0",
            @"DOTNET_EnableDiagnostics":@"0"
        }];
        if (test) env[@"S2A_FRAMES_TSV"]=join(root,@"frames.tsv");
        if (test) env[@"DM_NVN_SHOT"]=[@"1,60,180:" stringByAppendingString:join(root,@"frame-%d.png")];
        NSTask *proc=[NSTask new];
        proc.executableURL=[NSURL fileURLWithPath:@"/usr/bin/sandbox-exec"];
        proc.arguments=@[@"-p",@"(version 1)(allow default)(deny network*)",exe,image];
        proc.currentDirectoryURL=[NSURL fileURLWithPath:docs]; proc.environment=env;
        NSString *log=join(root,@"host.log");
        int fd=open(log.fileSystemRepresentation,O_CREAT|O_TRUNC|O_WRONLY|O_NOFOLLOW,0600);
        if(fd<0) return 73;
        NSFileHandle *out=[[NSFileHandle alloc] initWithFileDescriptor:fd closeOnDealloc:YES];
        proc.standardError=out; proc.standardOutput=out;
        NSError *error=nil;
        if (![proc launchAndReturnError:&error]) { NSLog(@"%@",error); return 71; }
        if(test) {
            // A bounded smoke test only. Never terminate a live player session.
            for(int i=0;i<600 && proc.running;i++) {
                if([[NSFileManager defaultManager] fileExistsAtPath:join(root,@"frame-180.png")]) {
                    usleep(500000); break;
                }
                usleep(100000);
            }
            if(proc.running) {
                [proc terminate];
                for(int i=0;i<30 && proc.running;i++) usleep(100000);
                if(proc.running) kill(proc.processIdentifier,SIGKILL);
                [proc waitUntilExit]; return 124;
            }
        }
        [proc waitUntilExit];
        return proc.terminationReason==NSTaskTerminationReasonExit ? proc.terminationStatus : 128+proc.terminationStatus;
    }
}
