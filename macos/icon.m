#import <Cocoa/Cocoa.h>

static NSColor *rgb(unsigned int hex) {
    return [NSColor colorWithSRGBRed:((hex >> 16) & 255) / 255.0
                               green:((hex >> 8) & 255) / 255.0
                                blue:(hex & 255) / 255.0 alpha:1];
}

// Unflipped 80-point canvas, leaving a transparent margin around the 64-point tile.
static void drawMark(CGFloat scale) {
    NSAffineTransform *transform = [NSAffineTransform transform];
    [transform scaleBy:scale];
    [transform concat];
    NSRect rect = NSMakeRect(8, 8, 64, 64);
    NSBezierPath *tile = [NSBezierPath bezierPathWithRoundedRect:rect xRadius:14.5 yRadius:14.5];
    [NSGraphicsContext saveGraphicsState];
    NSShadow *shadow = [NSShadow new];
    shadow.shadowColor = [rgb(0x1a1747) colorWithAlphaComponent:0.28];
    shadow.shadowOffset = NSMakeSize(0, -scale);
    shadow.shadowBlurRadius = 1.7 * scale;
    [shadow set];
    [rgb(0x5747ce) setFill];
    [tile fill];
    [NSGraphicsContext restoreGraphicsState];

    NSGradient *surface = [[NSGradient alloc] initWithColors:
        @[rgb(0x9286fc), rgb(0x6558df), rgb(0x4939bd)]];
    [surface drawInBezierPath:tile angle:-70];
    NSBezierPath *rim = [NSBezierPath bezierPathWithRoundedRect:NSInsetRect(rect, .45, .45)
                                                        xRadius:14 yRadius:14];
    [[NSColor colorWithWhite:1 alpha:.21] setStroke];
    rim.lineWidth = .75;
    [rim stroke];

    for (int i = 0; i < 2; ++i) {
        CGFloat y = 31 + 9 * i;
        NSBezierPath *layer = [NSBezierPath bezierPath];
        [layer moveToPoint:NSMakePoint(20, y)];
        [layer lineToPoint:NSMakePoint(40, y - 11)];
        [layer lineToPoint:NSMakePoint(60, y)];
        layer.lineWidth = 4.4;
        layer.lineCapStyle = NSLineCapStyleRound;
        layer.lineJoinStyle = NSLineJoinStyleRound;
        [rgb(i ? 0xdad8ff : 0x9debdc) setStroke];
        [layer stroke];
    }

    NSBezierPath *top = [NSBezierPath bezierPath];
    [top moveToPoint:NSMakePoint(20, 49)];
    [top lineToPoint:NSMakePoint(40, 60)];
    [top lineToPoint:NSMakePoint(60, 49)];
    [top lineToPoint:NSMakePoint(40, 38)];
    [top closePath];
    NSGradient *paper = [[NSGradient alloc] initWithStartingColor:rgb(0xebeaff)
                                                       endingColor:NSColor.whiteColor];
    [paper drawInBezierPath:top angle:90];
}

static NSData *png(NSInteger size) {
    NSBitmapImageRep *bitmap = [[NSBitmapImageRep alloc]
        initWithBitmapDataPlanes:NULL pixelsWide:size pixelsHigh:size bitsPerSample:8
        samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSCalibratedRGBColorSpace
        bytesPerRow:0 bitsPerPixel:0];
    [NSGraphicsContext saveGraphicsState];
    NSGraphicsContext.currentContext = [NSGraphicsContext graphicsContextWithBitmapImageRep:bitmap];
    NSRectFillUsingOperation(NSMakeRect(0, 0, size, size), NSCompositingOperationClear);
    drawMark(size / 80.0);
    [NSGraphicsContext restoreGraphicsState];
    return [bitmap representationUsingType:NSBitmapImageFileTypePNG properties:@{}];
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc != 2) {
            fprintf(stderr, "Usage: %s AppIcon.iconset\n", argv[0]);
            return 2;
        }
        NSString *folder = [NSString stringWithUTF8String:argv[1]];
        NSError *error = nil;
        if (![NSFileManager.defaultManager createDirectoryAtPath:folder
            withIntermediateDirectories:YES attributes:nil error:&error]) {
            NSLog(@"%@", error);
            return 1;
        }
        for (NSNumber *points in @[@16, @32, @128, @256, @512]) {
            for (int density = 1; density <= 2; density++) {
                NSString *name = [NSString stringWithFormat:@"icon_%@x%@%@.png",
                                  points, points, density == 2 ? @"@2x" : @""];
                NSString *path = [folder stringByAppendingPathComponent:name];
                if (![png(points.integerValue * density) writeToFile:path
                        options:NSDataWritingAtomic error:&error]) {
                    NSLog(@"%@ %@", name, error);
                    return 1;
                }
            }
        }
    }
    return 0;
}
