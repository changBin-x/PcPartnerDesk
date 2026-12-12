import Desk.Display 1.0
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import "Panel.js" as Panel

ApplicationWindow {
    id: root
    visible: true
    title: "电脑桌面伴侣  ·  PcPartnerDesk"
    width: Math.min(Screen.width, 1290)
    height: Math.min(Screen.height, 856)
    minimumWidth: 920
    minimumHeight: 620
    font.pixelSize: 14
    property int page: 0
    property var dataSet: ({})
    property var prefs: dataSet.settings || ({})
    property var m: dataSet.metrics || ({})
    property var gpu: m.gpu || ({})
    property var devices: dataSet.devices || []
    property string chosen: ""
    property var node: devices.find(n=>n.id===chosen) || ({})
    property bool pico: chosen ? node.kind==="pico" : samplePico
    property bool samplePico: false
    property bool editable: !!(node.paired && node.online)
    property bool dark: prefs.appearance==="dark" || (prefs.appearance!=="light" && Qt.styleHints.colorScheme===Qt.Dark)
    readonly property color ink: dark?"#f1f5fa":"#172433"
    readonly property color muted: dark?"#adb8c6":"#5a6879"
    readonly property color paper: dark?"#22272e":"#ffffff"
    readonly property color line: dark?"#39414c":"#dce3eb"
    readonly property color accent: dark?"#83c5ff":"#0768b8"
    readonly property color tint: dark?"#253f56":"#e3f0fd"
    color: dark?"#191d23":"#f4f7fa"
    palette.window: paper
    palette.windowText: ink
    palette.text: ink
    palette.base: paper
    palette.button: root.color
    palette.buttonText: ink
    palette.highlight: "#116eb4"
    palette.highlightedText: "white"
    palette.placeholderText: muted
    property bool busy: false
    property string note: ""
    property bool bad: false
    property int activation: -1
    onChosenChanged: { if(wizard.step===4)wizard.step=0 }
    property var networks: ({ssids:[],ports:[],aps:[]})
    property var shot: ({})
    property string draft: ""
    property int themeRevision: -1
    property int tab: 0
    property bool offline: false
    property var confirmations: ({})
    property var themes: pico ? ["A","B","C","D","E"] : ["A","B","C","D"]
    property string selectedTheme: draft || node.theme || (pico?"E":"A")
    property var tabs: pico?["监控","时钟天气"]:["主页","性能","今日大历","本周历","月历"]
    property string viewKey: (pico?["home","clock"]:["home","monitor","day","week","month"])[tab]||"home"
    property var pages: ["监控台","我的设备","屏幕主题","网络配网","主机管理","诊断","设置","主题对比"]
    property var glyph: ["desk","devices","themes","wifi","hosts","diag","settings","compare"]
    property string selectionTitle: chosen ? (node.name||node.model||"等待重连")+"  ·  "+(node.model||"") : (pico?"Pico W":"ET700")+"  ·  本地预览"
    property string connState: !node.id?"未选择设备":!node.online?"已离线":node.legacy?"旧版兼容":!node.paired?"待配对":"在线"
    function has(cap) { return editable && (node.caps||[]).includes(cap) }
    function showNote(message,failed) {
        note=message; bad=!!failed; hideNote.restart()
    }
    function send(op,params) {
        if (busy) return
        busy=true
        const request=Object.assign({op:op,device:chosen,revision:node.revision},params||{})
        backend.send(request)
    }
    function save(values) {send("prefs",{values:values})}
    function modify(values) {send("set",{values:values})}
    function confirm(text,op,params) {
        confirmations={op:op,target:chosen,values:Object.assign({revision:node.revision},params||{})}
        consentText.text=text
        consent.open()
    }
    function select(id,p) {
        chosen=id
        samplePico=p
        reset()
        if(editable)send("get")
    }
    function reset() {
        draft=""; themeRevision=-1; tab=0; offline=false; shot={}
        pin.clear(); aliasInput.clear(); password.clear(); otp.clear()
        order=[]; orderBase=-1
    }
    function chooseTheme(k) {
        if (!draft) themeRevision=node.revision===undefined?-1:node.revision
        draft=k
    }
    function hostName(key) {return (node.host_names||{})[key] || key.slice(0,8)}
    function pct(v) {return v==null?"N/A":v+"%"}
    function temp(v) {return v==null?"N/A":v+"℃"}
    function rate(v) {return v==null?"N/A":v>=1000000?(v/1e6).toFixed(2)+" MB/s":(v/1000).toFixed(1)+" KB/s"}
    function sample() {backend.send({op:"snapshot"})}
    onPageChanged: { area.contentY=0; if(page!==0)shot={}; if(page!==1)pin.clear(); if(page!==3){password.clear();otp.clear()} }
    Component.onCompleted: sample()
    Timer { interval: root.visibility===Window.Minimized?3500:1000;running:true; repeat:true; onTriggered: sample() }
    Timer { id:hideNote; interval:6000; onTriggered:note="" }
    Connections {
        target: backend
        function onChanged(value) {
            if (activation>=0 && value.activate!==activation) {root.showNormal();root.raise();root.requestActivate()}
            activation=value.activate
            dataSet=value
            if (chosen && !node.id) select("",false)
            if (!has("wifi") && wizard.step===4)wizard.step=0
        }
        function onResult(op,reply) {
            if(op!=="snapshot")busy=false
            if(!reply.ok) {showNote(reply.error,true);if(op==="set"){draft="";order=[]}}
            else if(op==="shot") {if(reply.value.id===chosen)shot=reply.value}
            else if(op==="networks") {networks=reply.value; showNote("已更新附近网络和 Pico W 串口")}
            else {
                showNote(reply.value)
                if(op==="forget")select("",pico)
                if(op==="set"){draft="";order=[];aliasInput.clear()}
            }
            if(op!=="snapshot") sample()
        }
    }
    component Word: Text {
        textFormat:Text.PlainText
        color:ink
        font.pixelSize:14
        elide: Text.ElideRight
        verticalAlignment:Text.AlignVCenter
    }
    component Heading: Word {font.pixelSize:17; font.weight:Font.DemiBold}
    component Hint: Word {font.pixelSize:13;color:muted;wrapMode:Text.Wrap;Layout.fillWidth:true}
    component Gap: Item {Layout.fillWidth:true}
    component Rule: Rectangle { color:line;Layout.fillWidth:true; implicitHeight:1 }
    component Card: Rectangle {
        color:paper;radius:12;border.color:line
        Layout.fillWidth:true
        implicitHeight:inside.implicitHeight+40
        default property alias contents: inside.data
        property alias body:inside
        ColumnLayout {id:inside;anchors{left:parent.left;right:parent.right;top:parent.top;margins:20} spacing:15}
    }
    component Btn: Button {
        id:b
        property bool primary:false
        property bool active:false
        property string iconKey:""
        horizontalPadding:14;verticalPadding:8
        implicitHeight:36
        implicitWidth:label.implicitWidth+horizontalPadding*2
        opacity:enabled?1:0.48
        background:Rectangle {radius:7;color:b.down?"#4685bc":b.primary?(b.hovered?"#217bc1":"#0967b5"):b.active||b.hovered?tint:paper;border.color:b.primary||b.active||b.visualFocus?accent:line}
        contentItem:RowLayout {
            id:label;spacing:7
            Image { visible:b.iconKey!=="";source:visible?Panel.icon(b.iconKey,b.primary?"#ffffff":accent):"";Layout.preferredWidth:17;Layout.preferredHeight:17}
            Word { text:b.text;color:b.primary?"white":b.active?accent:ink;font.weight:b.primary||b.active?Font.Medium:Font.Normal }
        }
    }
    component Detail: RowLayout {
        property string label:""
        property string value:""
        Layout.fillWidth:true
        Word {text:parent.label;color:muted;Layout.minimumWidth:70}
        Word {text:parent.value;Layout.fillWidth:true;horizontalAlignment:Text.AlignRight}
    }
    component Field: TextField {
        Layout.preferredHeight:38
        selectByMouse:true
        color:ink
        background:Rectangle{color:paper;radius:6;border.color:parent.activeFocus?accent:line}
    }
    component Pick: ComboBox {
        implicitHeight:37
        implicitWidth:238
        background:Rectangle {radius:6;color:paper;border.color:parent.activeFocus?accent:line}
    }
    component DisplayPane: Rectangle {
        id:display
        property string themeKey:selectedTheme
        property bool captured:false
        property bool full:false
        color:"#10151b";border.color:"#384454";radius:full?0:12
        Layout.alignment:Qt.AlignHCenter
        Layout.preferredWidth:pico?(full?128:268):Math.min(814,parent.width)
        Layout.preferredHeight:pico?(full?160:334):Math.round((Layout.preferredWidth-14)*0.6)+14
        PanelView {
            objectName:"panel"
            anchors.fill:parent;anchors.margins:display.full?0:7
            visible:!display.captured
            drawing:visible && root.visibility!==Window.Minimized ?
                Panel.makeScreen(dataSet,node,pico,display.themeKey,viewKey,offline):""
        }
        Image {
            anchors.fill:parent;anchors.margins:display.full?0:7
            visible:display.captured
            cache:false
            source:display.captured?shot.frame:""
        }
    }
    component Swatch: Row {
        property string themeKey:"A"
        spacing:2
        Repeater {
            model:[Panel.themes[parent.themeKey].bg,Panel.themes[parent.themeKey].alt,
                   Panel.themes[parent.themeKey].colors[0],Panel.themes[parent.themeKey].colors[1]]
            Rectangle {width:12;height:22;radius:3;color:modelData;border.color:"#18000000"}
        }
    }
    Dialog {
        id:consent; anchors.centerIn:parent;modal:true;title:"确认操作";width:455
        standardButtons:Dialog.Ok | Dialog.Cancel
        contentItem:Hint {id:consentText;lineHeight:1.4}
        onAccepted: {
            if(confirmations.target===chosen)send(confirmations.op,confirmations.values)
            confirmations={}
        }
        onRejected:confirmations={}
    }
    Popup {
        id:zoom;modal:true;focus:true;anchors.centerIn:parent;padding:10
        width:pico?148:820;height:pico?180:500
        closePolicy:Popup.CloseOnEscape | Popup.CloseOnPressOutside
        background:Rectangle {color:"#141b22";radius:11}
        DisplayPane {anchors.fill:parent;full:true;captured:!!shot.frame;MouseArea{anchors.fill:parent;onClicked:zoom.close()}}
    }
    Rectangle {
        id:rail;width:root.width<1100?168:205;anchors{top:parent.top;bottom:parent.bottom;left:parent.left}
        color:dark?"#1d2229":"#edf3f9"
        ColumnLayout {
            anchors.fill:parent;anchors.margins:13;spacing:5
            RowLayout {
                Layout.topMargin:12;Layout.leftMargin:6;Layout.bottomMargin:26;spacing:10
                Image {source:"logo.svg";Layout.preferredWidth:34;Layout.preferredHeight:34}
                Column {
                    Word {text:"电脑桌面伴侣";font.weight:Font.DemiBold;font.pixelSize:16}
                    Word {text:"PcPartnerDesk";font.pixelSize:12;color:muted}
                }
            }
            Repeater {
                model:7
                delegate:AbstractButton {
                    id:nav
                    required property int index
                    Layout.fillWidth:true;Layout.preferredHeight:45
                    property bool selected:index===page || (index===2 && page===7)
                    text:pages[index]
                    background:Rectangle {
                        radius:8;color:nav.selected?paper:nav.hovered?tint:"transparent"
                        Rectangle {visible:nav.selected;anchors.verticalCenter:parent.verticalCenter;width:3;height:21;color:accent;radius:2}
                    }
                    contentItem:RowLayout {
                        spacing:13
                        Image {source:Panel.icon(glyph[index],nav.selected?accent:muted);Layout.preferredHeight:20;Layout.preferredWidth:20;Layout.leftMargin:14}
                        Word {text:nav.text;color:nav.selected?accent:ink;font.weight:nav.selected?Font.DemiBold:Font.Normal;Layout.fillWidth:true}
                    }
                    onClicked:page=index
                }
            }
            Gap{Layout.fillHeight:true}
            Rule {}
            RowLayout {
                Layout.margins:7;spacing:9
                Image {source:Panel.icon("hosts",accent);Layout.preferredWidth:21;Layout.preferredHeight:21}
                ColumnLayout {spacing:3
                    Word {text:m.host||"本机";font.weight:Font.Medium;Layout.fillWidth:true}
                    Hint {text:(m.os==="windows"?"Windows":"Ubuntu")+"  ·  "+(prefs.paused?"已暂停":"本机")}
                }
            }
        }
    }
    ColumnLayout {
        anchors{left:rail.right;right:parent.right;top:parent.top;bottom:parent.bottom;margins:24}
        spacing:20
        RowLayout {
            Word {text:pages[page];font.pixelSize:27;font.weight:Font.DemiBold}
            Gap {}
            BusyIndicator {running:busy;visible:running;Layout.preferredWidth:26;Layout.preferredHeight:26}
            Pick {
                id:chooser
                objectName:"devicePicker"
                model:["ET700  ·  本地预览","Pico W  ·  本地预览"].concat(devices.map(n=>(n.name||n.model)+" · "+n.id.slice(n.kind==="et"?0:-6,n.kind==="et"?8:undefined)))
                currentIndex:chosen?2+devices.findIndex(n=>n.id===chosen):samplePico?1:0
                enabled:!busy
                onActivated:i=>select(i<2?"":devices[i-2].id,i===1)
            }
            Btn {iconKey:"refresh";text:"发现";enabled:!busy;onClicked:send("scan")}
            Btn {primary:true;iconKey:"add";text:"添加设备";onClicked:{page=1;send("scan")}}
        }
        Flickable {
            id:area;Layout.fillHeight:true;Layout.fillWidth:true;clip:true
            contentWidth:width;contentHeight:details.implicitHeight+8;boundsBehavior:Flickable.StopAtBounds
            ScrollBar.vertical:ScrollBar { }
            ColumnLayout {
                id:details;width:area.width-10;spacing:16
                RowLayout {
                    visible:page===0||page===2
                    spacing:16
                    Card {
                        Layout.preferredWidth:720
                        Layout.minimumWidth:415
                        RowLayout {
                            Heading {text:shot.frame?"设备单帧":page===2?Panel.themeLabel(selectedTheme):draft?"主题草稿":"屏幕预览"}
                            Hint {text:shot.frame?Qt.formatTime(new Date(shot.at*1000),"hh:mm:ss"):(pico?"128 × 160":"800 × 480")+"  ·  本机绘制"}
                            Btn {visible:!!shot.frame; text:"实时预览";onClicked:shot={}}
                            Btn {visible:page===0&&has("shot");text:"取帧";iconKey:"camera";enabled:!busy;onClicked:send("shot")}
                            Btn {text:"原尺寸";iconKey:"expand";onClicked:zoom.open()}
                        }
                        DisplayPane {captured:!!shot.frame}
                        Flow {
                            Layout.fillWidth:true;spacing:5;visible:!shot.frame
                            Repeater {model:tabs
                                Btn {text:modelData;active:tab===index;onClicked:tab=index;horizontalPadding:10}
                            }
                            Btn {visible:!pico && tab===0;text:offline?"显示主机":"模拟离线";onClicked:offline=!offline}
                        }
                        Hint {text:shot.frame?"已保留抓取时刻的画面，点「取帧」可更新。":
                              "按本机时间和性能绘制  ·  "+(node.status&&node.online?(node.status.stale?"天气为设备缓存":"天气来自设备"):"天气等待读取")+"  ·  切页仅用于预览"}
                    }
                    Card {
                        visible:page===0
                        Layout.preferredWidth:290;Layout.maximumWidth:330;Layout.minimumWidth:248
                        Layout.fillHeight:true
                        RowLayout {
                            Heading {text:"设备信息"} Gap {}
                            Word {text:"●  "+connState;color:editable?"#168961":muted;font.pixelSize:13}
                        }
                        Rule {}
                        Detail {label:"设备型号";value:pico?"Pico W":"ET700"}
                        Detail {label:"设备 ID";value:node.id?(pico?node.id.slice(-8):node.id.slice(0,8)):"—"}
                        Detail {label:"IP 地址";value:node.ip||"—"}
                        Detail {label:"监控主机";value:node.online&&node.status&&node.status.host?hostName(node.status.host):"—"}
                        Detail {label:"屏幕主题";value:node.theme?Panel.themeLabel(node.theme):"未读取"}
                        Rule {}
                        Hint {text:editable?"仅向选中的设备发送操作。":"在同一局域网发现设备后，使用屏幕上的六位码完成配对。"}
                        Btn {text:"管理设备";iconKey:"devices";Layout.fillWidth:true;onClicked:page=1}
                        Btn {text:"切换主题";primary:true;Layout.fillWidth:true;onClicked:page=2}
                    }
                    Card {
                        visible:page===2;Layout.preferredWidth:300;Layout.maximumWidth:335;Layout.minimumWidth:250
                        RowLayout {Heading {text:"选择主题"} Gap {} Btn {text:"对比";iconKey:"compare";onClicked:page=7}}
                        Repeater {
                            model:themes
                            delegate:AbstractButton {
                                id:option
                                required property string modelData
                                Layout.fillWidth:true;Layout.preferredHeight:57
                                background:Rectangle {color:selectedTheme===option.modelData?tint:option.hovered?root.color:paper;radius:8;border.color:selectedTheme===option.modelData?accent:line}
                                contentItem:RowLayout {
                                    Swatch {themeKey:option.modelData;Layout.leftMargin:10}
                                    ColumnLayout {spacing:2
                                        Word {text:Panel.themeLabel(option.modelData);font.weight:Font.Medium}
                                        Hint {text:Panel.themes[option.modelData].note}
                                    }
                                    Word {text:option.modelData===node.theme?"已用":"";color:accent;Layout.rightMargin:8}
                                }
                                onClicked:chooseTheme(option.modelData)
                            }
                        }
                        Hint {text:has("theme")?"预览不会修改设备。应用后将读回核对。":"请先选择已配对且支持主题的在线设备。"}
                        RowLayout {
                            Btn {text:"撤销";enabled:!!draft;onClicked:draft=""}
                            Btn {
                                text:"应用到设备";primary:true;Layout.fillWidth:true
                                enabled:!busy&&has("theme")&&!!draft&&draft!==node.theme
                                // 使用开始预览时的配置版本，避免覆盖期间其他主机的修改。
                                onClicked:root.send("set",{revision:root.themeRevision,values:{theme:root.draft}})
                            }
                        }
                    }
                }
                GridLayout {
                    visible:page===7;columns:2;rowSpacing:16;columnSpacing:16;Layout.fillWidth:true
                    Repeater {
                        model:themes
                        Card {
                            Layout.preferredWidth:1
                            RowLayout {
                                Swatch {themeKey:modelData}
                                Heading {text:Panel.themeLabel(modelData)}
                                Gap {}
                                Btn {text:"预览";onClicked:{chooseTheme(modelData);page=2}}
                            }
                            DisplayPane {themeKey:modelData}
                        }
                    }
                }
                Card {
                    visible:page===1
                    RowLayout {Heading {text:"局域网设备"} Gap{} Btn{text:"首次配网";iconKey:"wifi";onClicked:page=3}}
                    Hint {visible:!devices.length;text:"还没有发现设备。请确认设备与电脑接入同一个无线局域网，或使用首次配网。"}
                    Repeater {
                        model:devices
                        RowLayout {
                            property var n:modelData
                            Layout.fillWidth:true;spacing:15
                            Image {source:Panel.icon("devices",accent);Layout.preferredWidth:24;Layout.preferredHeight:24}
                            ColumnLayout {
                                Word {text:(n.name||n.model)+"   ·   "+(n.ip||"等待地址");font.weight:Font.Medium}
                                Hint {text:n.model+"    "+(n.kind==="et"?"指纹 "+n.id.slice(0,8):n.id)+"   ·   "+(!n.online?"离线":n.paired?"已配对":n.legacy?"旧版固件":"待配对")}
                            }
                            Btn {active:chosen===n.id;text:active?"已选择":"选择";enabled:!busy;onClicked:select(n.id,n.kind==="pico")}
                        }
                    }
                }
                Card {
                    visible:page===1&&!!chosen
                    Heading {text:selectionTitle}
                    Hint {text:node.legacy?"旧固件只提供兼容监控与配网，升级固件后可配对管理。":
                        editable?"配置版本 "+node.revision+"   ·   "+(node.caps||[]).map(c=>({"theme":"主题","hosts":"主机","name":"名称","revoke":"撤销授权","shot":"单帧","wifi":"换网","brightness":"亮度"})[c]||c).join(" / "):
                        !node.online?"等待同一设备上线。IP 更换后会重新核验设备身份。":
                        pico?"点击「请求配对」，再输入 Pico W 显示的六位临时码。":"长按 ET700「返回」1.5 秒，核对屏幕指纹 "+(chosen||"").slice(0,8)+" 后输入六位临时码。"}
                    RowLayout {
                        visible:!!node.online&&!node.paired&&!node.legacy
                        Btn {visible:pico;text:"请求配对";enabled:!busy;onClicked:send("begin")}
                        Field {id:pin;placeholderText:"六位临时码";echoMode:TextInput.Password;validator:RegularExpressionValidator{regularExpression:/[0-9]{0,6}/} Layout.preferredWidth:176}
                        Btn {primary:true;text:"确认配对";enabled:pin.text.length===6&&!busy;onClicked:{send("pair",{code:pin.text});pin.clear()}}
                    }
                    RowLayout {
                        visible:has("name")
                        Word {text:"设备名称";Layout.minimumWidth:86}
                        Field {id:aliasInput;placeholderText:node.name||"输入新名称";maximumLength:24;Layout.preferredWidth:256}
                        Btn {text:"保存名称";enabled:!!aliasInput.text.trim()&&!busy;onClicked:modify({name:aliasInput.text.trim()})}
                    }
                    RowLayout {
                        visible:has("brightness")
                        Word {text:"屏幕亮度";Layout.minimumWidth:86}
                        Slider {id:brightness;from:0;to:100;stepSize:1;value:node.brightness||0;Layout.preferredWidth:246}
                        Word {text:Math.round(brightness.value)+"%"}
                        Btn {text:"应用亮度";enabled:!busy;onClicked:modify({brightness:Math.round(brightness.value)})}
                    }
                    RowLayout {
                        visible:!!node.paired
                        Btn {text:"读取配置";enabled:!busy;onClicked:send("get")}
                        Btn {text:"选择主题";visible:has("theme");onClicked:page=2}
                        Btn {text:"主机顺序";visible:has("hosts");onClicked:page=4}
                        Gap {}
                        Btn {text:"移除本机记录";enabled:!busy;onClicked:confirm("从此电脑移除 "+selectionTitle+" 记录？设备仍保留授权，可在主机管理里单独撤销。","forget")}
                    }
                }
                Card {
                    visible:page===3
                    RowLayout {Heading{text:"连接无线网络"} Gap{} Btn{text:"查找网络与串口";iconKey:"refresh";enabled:!busy;onClicked:send("networks")}}
                    Hint {text:"设备使用 2.4 GHz Wi-Fi。试连成功后保存。回到原网络后，在「我的设备」核对设备身份并配对。"}
                    Flow {
                        id:wizard; Layout.fillWidth:true;spacing:8
                        property int step:0
                        Repeater {model:["手机扫码","ET700 热点","Pico W 热点","Pico W USB","在线换网"]
                            Btn {text:modelData;active:wizard.step===index;visible:index!==4||has("wifi");onClicked:{wizard.step=index;password.clear();otp.clear()}}
                        }
                    }
                    Rule {}
                    ColumnLayout {
                        visible:wizard.step===0;spacing:16;Layout.fillWidth:true
                        Heading {text:"01    连接设备热点"}
                        Hint {text:"ET700 长按「活动」1.5 秒。Pico W 未配置时自动开启热点，原网络断开两分钟后也会进入配网。用手机扫描第一张二维码并保持连接。"}
                        Heading {text:"02    打开配网页"}
                        Hint {text:"扫描第二张二维码，或在手机浏览器访问 http://192.168.4.1/ 。选取家庭网络，提交后等待试连结果。"}
                        Heading {text:"03    返回这里完成配对"}
                        Btn {text:"发现设备";primary:true;onClicked:{page=1;send("scan")}}
                    }
                    ColumnLayout {
                        visible:wizard.step>0;spacing:14;Layout.fillWidth:true
                        Hint {text:wizard.step===3?"请用 USB 数据线连接 Pico W，选择匹配的串口。":wizard.step===4?
                            "目标设备  ·  "+selectionTitle+"    "+connState:"配网期间电脑会暂时断开当前 Wi-Fi。提交完成后将尝试恢复原连接。"}
                        RowLayout {
                            visible:wizard.step===1||wizard.step===2
                            Word {text:"设备热点";Layout.minimumWidth:95}
                            Pick {id:ap;model:networks.aps.filter(n=>wizard.step===1?n==="UsefulPanel-ET700":n.startsWith("桌面伴侣-"));displayText:currentText||"请先查找网络"}
                            Field {id:otp;visible:wizard.step===2;placeholderText:"屏幕六位码";maximumLength:6;echoMode:TextInput.Password;Layout.preferredWidth:160}
                        }
                        RowLayout {
                            visible:wizard.step===3
                            Word {text:"串口";Layout.minimumWidth:95}
                            Pick {id:port;model:networks.ports;displayText:currentText||"请先查找串口"}
                        }
                        RowLayout {
                            Word {text:"目标 Wi-Fi";Layout.minimumWidth:95}
                            Field {id:ssid;Layout.preferredWidth:238;placeholderText:"输入或选择网络名称"}
                            Pick {model:networks.ssids;displayText:"选择附近网络";onActivated:i=>ssid.text=model[i]}
                        }
                        RowLayout {
                            Word {text:"无线密码";Layout.minimumWidth:95}
                            Field {id:password;Layout.preferredWidth:238;placeholderText:"开放网络留空";echoMode:TextInput.Password}
                        }
                        Btn {
                            text:"确认并试连";primary:true
                            enabled:!busy&&!!ssid.text&&(wizard.step===4?has("wifi"):wizard.step===3?!!port.currentText:!!ap.currentText&&(wizard.step!==2||otp.text.length===6))
                            onClicked:{
                                const mode=wizard.step
                                const req={method:["","et_ap","pico_ap","usb","online"][mode],confirmed:true,ap:ap.currentText,port:port.currentText,otp:otp.text,ssid:ssid.text,psk:password.text}
                                const target=mode===4?selectionTitle:mode===3?req.port:req.ap
                                confirm("向 "+target+" 提交目标网络 "+ssid.text+"？"+(mode<3?" 电脑会临时切换 Wi-Fi。开放热点会明文发送密码，请在可信环境确认目标热点。":""),mode===4?"wifi":"provision",req)
                                password.clear();otp.clear()
                            }
                        }
                    }
                }
                Card {
                    visible:page===4
                    Heading {text:"设备上的监控主机"}
                    Hint {text:has("hosts")?"拖动左侧手柄或使用箭头排序。首选主机离线时自动回退，恢复后切回。其他电脑可在各自的 Desk 上独立配对。":"选择已配对且支持主机管理的终端后，可以调整设备上的优先级。"}
                    ColumnLayout {
                        visible:has("hosts");Layout.fillWidth:true
                        Repeater {
                            model:order.length?order:(node.hosts||[])
                            RowLayout {
                                id:hostRow
                                required property int index
                                required property string modelData
                                Layout.fillWidth:true;Layout.preferredHeight:50;spacing:10
                                Item {
                                    Layout.preferredWidth:34;Layout.preferredHeight:46
                                    Image {
                                        id:handle;width:24;height:24;y:11
                                        source:Panel.icon("sort",accent)
                                        MouseArea {
                                            anchors.fill:parent;cursorShape:Qt.OpenHandCursor
                                            drag.target:handle;drag.axis:Drag.YAxis
                                            onReleased:{
                                                const delta=Math.round((handle.y-11)/(hostRow.height+5))
                                                handle.y=11
                                                moveHost(hostRow.index,delta)
                                            }
                                            onCanceled:handle.y=11
                                        }
                                    }
                                }
                                Word {text:(index+1)+"    "+hostName(modelData)+(modelData===prefs.host?"  · 本机":"");Layout.fillWidth:true}
                                Word {text:modelData.slice(0,8);color:muted}
                                Btn {text:"上移";enabled:index>0;onClicked:moveHost(index,-1)}
                                Btn {text:"下移";enabled:index+1<(node.hosts||[]).length;onClicked:moveHost(index,1)}
                                Btn {text:node.manual===modelData?"恢复自动":"设为首选";enabled:!busy;onClicked:modify({manual:node.manual===modelData?"":modelData})}
                                Btn {text:"撤销授权";visible:has("revoke");enabled:!busy;onClicked:confirm("从当前设备撤销 "+hostName(modelData)+" 的权限？重新连接需要再次配对。","revoke",{target:modelData})}
                            }
                        }
                        RowLayout {
                            visible:order.length>0
                            Btn {text:"保存顺序";primary:true;enabled:!busy;onClicked:send("set",{revision:orderBase,values:{hosts:order}})}
                            Btn {text:"取消";onClicked:order=[]}
                        }
                    }
                }
                Card {
                    visible:page===4||page===5
                    Heading {text:"本机采集  ·  "+(m.host||"等待采样")}
                    Hint {text:m.cpu_model||"—"}
                    Repeater {
                        model:m.gpus||[]
                        RowLayout {
                            Layout.fillWidth:true
                            Image {source:Panel.icon("gpu",accent);Layout.preferredWidth:24;Layout.preferredHeight:24}
                            ColumnLayout {Layout.fillWidth:true
                                Word {text:modelData.name;Layout.fillWidth:true;font.weight:Font.Medium}
                                Hint {text:modelData.source+"    使用率 "+pct(modelData.load)+"    温度 "+temp(modelData.temp)+(modelData.total&&modelData.used!=null?"    显存占比 "+pct(Math.round(modelData.used*100/modelData.total))+"  ("+modelData.used+" / "+modelData.total+" MiB)":"")}
                            }
                            Btn {text:prefs.gpu===modelData.id?"已指定":"监控此卡";active:prefs.gpu===modelData.id;onClicked:save({gpu:modelData.id})}
                        }
                    }
                    Hint {visible:!!prefs.gpu&&gpu.id!==prefs.gpu;text:"指定显卡不可用，已暂停显示该卡读数。"}
                    RowLayout {
                        Btn {text:"自动选择显卡";active:!prefs.gpu;onClicked:save({gpu:""})}
                        Gap {}
                        Word {text:"网卡"}
                        Pick {model:["自动选择"].concat(m.nics||[]);currentIndex:prefs.nic?model.indexOf(prefs.nic):0;onActivated:i=>save({nic:i?model[i]:""})}
                    }
                }
                Card {
                    visible:page===5
                    Heading {text:"服务状态"}
                    Detail {label:"后台";value:prefs.paused?"已暂停发送":"运行中"}
                    Detail {label:"最后采样";value:m.ts?Qt.formatDateTime(new Date(m.ts*1000),"yyyy-MM-dd hh:mm:ss"):"等待采集"}
                    Detail {label:"主机 ID";value:prefs.host||"—"}
                    Detail {label:"在线设备";value:String(devices.filter(n=>n.online).length)}
                    Detail {label:"服务告警";value:(dataSet.issues||[]).join(" / ")||"暂无"}
                    Hint {text:"ET700 使用 UDP 38700 发现主机，TCP 38701 读取指标。Pico W 使用 UDP 8765。旧服务占用端口时，请先在原客户端退出。"}
                    Btn {text:"重新发现";onClicked:send("scan")}
                }
                Card {
                    visible:page===6
                    Heading {text:"应用设置"}
                    Hint {visible:!!prefs.imported;text:"已读入旧版网卡、暂停和登录自启偏好，原配置仍保留。请逐台重新配对设备。"}
                    RowLayout {
                        Word {text:"窗口外观"} Gap{}
                        Pick {model:["跟随系统","浅色","深色"];currentIndex:["system","light","dark"].indexOf(prefs.appearance);onActivated:i=>save({appearance:["system","light","dark"][i]})}
                    }
                    Rule {}
                    Repeater {
                        model:[["autostart","登录后自动启动","登录时只启动后台和托盘。"],["background","关闭窗口后继续采集","关闭窗口释放界面进程。可从托盘再次打开。"],["paused","暂停指标发送","仍可发现和管理设备。"],["legacy","兼容旧版监控","允许局域网内未配对的旧设备读取主机指标。仅在可信网络使用。"]]
                        RowLayout {
                            Layout.fillWidth:true
                            ColumnLayout {
                                Word {text:modelData[1]}
                                Hint {text:modelData[2]}
                            }
                            Switch {checked:!!prefs[modelData[0]];enabled:!busy;onClicked:{const cfg={};cfg[modelData[0]]=checked;save(cfg)}}
                        }
                    }
                }
                Card {
                    visible:page===6
                    Heading {text:"关于"}
                    RowLayout {
                        Image {source:"logo.svg";Layout.preferredWidth:46;Layout.preferredHeight:46}
                        ColumnLayout {Word {text:"电脑桌面伴侣   PcPartnerDesk";font.weight:Font.DemiBold} Hint {text:"2.0.0 开发版  ·  ET700 与 Pico W"}}
                        Btn {text:"退出应用";onClicked:confirm("退出应用后停止采集和发送，并关闭窗口。","stop")}
                    }
                    Rule {}
                    Detail {label:"开发者邮箱";value:"bin_chang@qq.com"}
                    Detail {label:"开源仓库";value:"https://github.com/changBin-x/PcPartnerDesk    ·    待公开"}
                }
                GridLayout {
                    visible:page===0||page===5;columns:4;columnSpacing:12;Layout.fillWidth:true
                    Repeater {
                        model:4
                        Card {
                            Layout.preferredWidth:1;Layout.minimumWidth:128
                            RowLayout {
                                Image {source:Panel.icon(["chip","gpu","ram","net"][index],["#2680d0","#9259d5","#149283","#dd8521"][index]);Layout.preferredWidth:20;Layout.preferredHeight:20}
                                Word {text:["CPU","GPU","内存","网络"][index];font.weight:Font.Medium}
                            }
                            Word {text:[pct(m.cpu),pct(gpu.load),pct(m.ram),rate(m.rx)][index];font.pixelSize:25;font.weight:Font.DemiBold;Layout.fillWidth:true}
                            Hint {text:[temp(m.cpuTemp),gpu.name||"等待显卡",m.total?(m.used/1024).toFixed(1)+" / "+(m.total/1024).toFixed(1)+" GB":"—","↑ "+rate(m.tx)][index];maximumLineCount:1}
                        }
                    }
                }
            }
        }
    }
    property var order:[]
    property int orderBase:-1
    function moveHost(index,delta) {
        if(!delta)return
        const next=(order.length?order:node.hosts).slice()
        if(!order.length)orderBase=node.revision
        next.splice(Math.max(0,Math.min(next.length-1,index+delta)),0,next.splice(index,1)[0])
        order=next
    }
    Rectangle {
        visible:!!note;anchors.horizontalCenter:parent.horizontalCenter;anchors.bottom:parent.bottom;anchors.bottomMargin:18
        width:Math.min(680,notice.implicitWidth+50);height:notice.implicitHeight+26;radius:10;color:bad?"#9b332f":"#163953"
        Word {id:notice;width:parent.width-36;text:note;anchors.centerIn:parent;color:"white";wrapMode:Text.Wrap}
        MouseArea {anchors.fill:parent;onClicked:note=""}
    }
}
