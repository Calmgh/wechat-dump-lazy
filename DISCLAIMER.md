# 免责声明 / Disclaimer

最后更新：2026-12-10

## 中文

### 1. 用途限定

本项目（下称"本工具"）仅用于**在您本人拥有或已获明确授权的设备与账号上**，备份、检索、分析您本人有权访问的本地聊天数据。典型合法用途包括：个人数据归档、换机前备份、对自己的聊天记录做统计与情感分析。

### 2. 明确不做的事

本工具不提供、也不应被用于：

- 获取他人设备、他人账号、他人聊天记录；
- 绕过任何平台的访问控制以读取不属于您的数据；
- 规避监管、逃避审计、窃取商业秘密；
- 任何未经数据主体同意的监控、跟踪、骚扰或人格画像；
- 传输、出售、交易、公开他人聊天内容。

**在设备上能看到某条记录，不等于您有权公开、传播或将其用于其他目的。**

### 3. 技术风险由使用者承担

- 本工具需要**强制关闭并重新启动微信客户端**，可能造成未发送草稿丢失、当前会话中断。
- 抓取密钥依赖对微信进程的内存 hook，微信版本升级、反调试策略调整、系统安全软件拦截都可能导致失败或异常。
- 本工具读取的是本地数据库文件，**不修改**微信数据，但任何内存 hook 都存在导致客户端崩溃的理论可能。
- 解密产物是**完全明文**的 SQLite 数据库，包含您和联系人的全部聊天内容、昵称、备注、可能的手机号与地址。`.cache/key.txt` 中的密钥等同于这些数据的钥匙。
- 请自行保管 `dump/`、`.cache/` 与任何导出文件。把它们上传网盘、发给他人、提交进代码仓库，等同于泄露上述全部信息。

### 4. 第三方与平台条款

微信客户端、`Weixin.dll` 及相关组件归腾讯公司所有。本工具与腾讯公司无任何隶属、合作、授权或背书关系。使用本工具可能违反微信软件许可协议或相关服务条款，**由此产生的账号风险（如限制登录、封禁）由使用者自行承担**。本工具不对此作任何保证，也不提供任何规避手段。

### 5. 无担保

本工具依据 MIT 许可证"按现状"（AS IS）提供，不附带任何明示或默示担保，包括但不限于适销性、特定用途适用性、不侵权担保。作者不保证工具可用、结果准确、数据完整或运行不中断。

### 6. 责任限制

在适用法律允许的最大范围内，作者及贡献者不对因使用或无法使用本工具而产生的任何直接、间接、附带、特殊、惩罚性或后果性损失承担责任，包括但不限于数据丢失、设备损坏、账号受限、隐私泄露、业务中断、利润损失。

### 7. 使用者责任

下载、安装、运行本工具即表示您确认：

1. 您对目标设备和账号拥有合法所有权或明确授权；
2. 您已阅读并理解本声明；
3. 您对使用本工具的全部行为及其后果负责；
4. 您将遵守所在国家或地区的法律法规。

如不同意上述任何一条，请立即停止使用并删除本工具。

### 8. 合规提示

不同司法辖区对个人数据、通信秘密、隐私保护有不同规定。在中国大陆，未经同意获取、出售或提供公民个人信息可能触犯《刑法》第二百五十三条之一；《个人信息保护法》《数据安全法》对个人信息的处理、跨境传输亦有明确要求。**请在使用前确认您的行为在当地法律下合法。**

---

## English

### 1. Intended use

This tool is for **backing up, searching and analysing local chat data that you own or are explicitly authorised to access**, on devices and accounts you control. Legitimate uses include personal archiving, migrating to a new machine, and running statistics on your own history.

### 2. Explicitly out of scope

This tool must not be used to: access another person's device, account or conversations; bypass platform access controls; evade regulation or audits; conduct surveillance, stalking or profiling without the data subject's consent; or transfer, sell or publish anyone else's chat content.

**Being able to see a record on a device does not entitle you to publish it.**

### 3. Technical risk is yours

The tool force-closes and restarts the WeChat client, which can lose unsent drafts. Key extraction relies on hooking the client process; client updates, anti-debug changes or endpoint security products may break it or cause instability. The tool never modifies your WeChat data, but memory hooking carries a theoretical risk of crashing the client.

Decrypted output is a **fully plaintext** SQLite database containing every message, nickname, remark and potentially phone numbers and addresses. The file `.cache/key.txt` is the key to all of it. Guard `dump/`, `.cache/` and any export as you would guard your password.

### 4. Third parties

WeChat and `Weixin.dll` belong to Tencent. This project has no affiliation with, endorsement from, or authorisation by Tencent. Using this tool may violate the WeChat software licence or terms of service, and **any resulting account restriction is your own risk**. No guarantee is made and no circumvention is provided.

### 5. No warranty

Provided "AS IS" under the MIT licence, without warranty of any kind, express or implied, including merchantability, fitness for a particular purpose and non-infringement.

### 6. Limitation of liability

To the maximum extent permitted by law, the authors and contributors are not liable for any direct, indirect, incidental, special, punitive or consequential damages arising from the use of or inability to use this tool.

### 7. Your responsibility

By downloading or running this tool you confirm that you own or are authorised to access the target device and account, that you have read and understood this notice, that you are responsible for your actions and their consequences, and that you will comply with the laws of your jurisdiction.

### 8. Legal note

Rules on personal data and communications privacy differ by jurisdiction. In the EU, GDPR and the ePrivacy Directive apply; in China, the Criminal Law (Art. 253-1), the Personal Information Protection Law and the Data Security Law apply. **Confirm that your use is lawful where you live before running this tool.**

---

本声明不构成法律意见。若不确定自己的场景是否合法，请咨询律师。
This notice is not legal advice. Consult a lawyer if you are unsure about your situation.
