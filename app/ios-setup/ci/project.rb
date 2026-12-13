# Where You Stand: the Xcode project steps that used to need Xcode on a Mac, done by script on the cloud Mac.
# Adds PrivacyInfo.xcprivacy and GoogleService-Info.plist to the app bundle, turns on push (entitlements),
# and sets the version and build number. Uses the xcodeproj gem that ships with CocoaPods.
# Run from the app folder:  ruby ios-setup/ci/project.rb <marketing version> <build number>
require 'xcodeproj'
require 'fileutils'
ver, build = ARGV[0] || '1.0.0', ARGV[1] || '1'
path = 'ios/App/App.xcodeproj'
proj = Xcodeproj::Project.open(path)
app = proj.targets.find { |t| t.name == 'App' } or abort('No App target')
group = proj.main_group.find_subpath('App', false) or abort('No App group')

%w[PrivacyInfo.xcprivacy GoogleService-Info.plist].each do |f|
  next unless File.exist?("ios/App/App/#{f}")
  ref = group.files.find { |r| r.path == f } || group.new_reference(f)
  unless app.resources_build_phase.files_references.include?(ref)
    app.resources_build_phase.add_file_reference(ref)
    puts "added #{f} to the app bundle"
  end
end

# Main screen controller with the "My reps" button (ios-setup/MainViewController.swift)
FileUtils.cp('ios-setup/MainViewController.swift', 'ios/App/App/MainViewController.swift')
mref = group.files.find { |r| r.path == 'MainViewController.swift' } || group.new_reference('MainViewController.swift')
unless app.source_build_phase.files_references.include?(mref)
  app.source_build_phase.add_file_reference(mref)
  puts 'added MainViewController.swift'
end
sb = 'ios/App/App/Base.lproj/Main.storyboard'
xml = File.read(sb)
unless xml.include?('customClass="MainViewController"')
  new = xml.sub('customClass="CAPBridgeViewController" customModule="Capacitor"', 'customClass="MainViewController" customModule="App" customModuleProvider="target"')
  abort("Main.storyboard: CAPBridgeViewController not found\n" + xml) if new == xml
  File.write(sb, new); puts 'storyboard uses MainViewController'
end

File.write('ios/App/App/App.entitlements', <<~XML)
  <?xml version="1.0" encoding="UTF-8"?>
  <!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
  <plist version="1.0"><dict><key>aps-environment</key><string>production</string></dict></plist>
XML
group.files.find { |r| r.path == 'App.entitlements' } || group.new_reference('App.entitlements')

app.build_configurations.each do |c|
  s = c.build_settings
  s['CODE_SIGN_ENTITLEMENTS'] = 'App/App.entitlements'
  s['MARKETING_VERSION'] = ver
  s['CURRENT_PROJECT_VERSION'] = build
  s['TARGETED_DEVICE_FAMILY'] = '1'          # iPhone only for launch
  s['CODE_SIGN_STYLE'] = 'Automatic'
end
proj.save
puts "push on, version #{ver} (#{build})"
