```mermaid
graph LR
    %% ==================== 样式定义 ====================
    classDef inputExit fill:#E0E0E0,stroke:#9E9E9E,stroke-width:2px,color:#333;
    classDef mainControl fill:#E3F2FD,stroke:#2196F3,stroke-width:2.5px,color:#0D47A1,font-weight:bold;
    classDef operatorNode fill:#FFFFFF,stroke:#4CAF50,stroke-width:2px,color:#1B5E20;
    classDef guardNode fill:#FFEBEE,stroke:#F44336,stroke-width:2.5px,color:#B71C1C,font-weight:bold;
    classDef stateContainer fill:#F3E5F5,stroke:#9C27B0,stroke-width:2px,stroke-dasharray: 5 5,color:#4A148C;

    %% ==================== 顶部主链路 (从左到右) ====================
    In([用户输入]) ---> IR[1. Intent Router<br>识别RAG/摘要/对比/状态查询]
    IR ---> SP[2. Slot Parser<br>抽取Meeting/Agenda/Company/TDoc]
    SP ---> TD{3. Task Dispatcher<br>条件分支路由}

    %% ==================== 四条任务分支 (并行横向展开) ====================
    
    %% 分支一：RAG 问答
    TD ---->|RAG 问答| R1[4. Retriever<br>Metadata Filter + BGE-M3 + BM25]
    R1 ---> AW1[7. Answer Writer<br>生成带引用回复]
    AW1 ---> VG1

    %% 分支二：单篇 TDoc 摘要
    TD ---->|单篇摘要| DS2[4. Document Selector<br>精确匹配 TDoc ID / 标题]
    DS2 ---> MS2[5. Map Summarizer<br>单篇文稿多段摘要]
    MS2 ---> RW2[7. Answer / Report Writer<br>结构化输出]
    RW2 ---> VG2

    %% 分支三：Agenda 议题汇总
    TD ---->|Agenda 汇总| R3[4. Retriever<br>按 Meeting + Agenda 批量召回]
    R3 ---> MS3[5. Map Summarizer<br>多文稿逐篇生成中间摘要]
    MS3 ---> GA3[6. Group Aggregator<br>按议题/时间线/来源聚合]
    GA3 ---> RW3[7. Report Writer<br>生成议题汇总报告]
    RW3 ---> VG3

    %% 分支四：公司观点对比
    TD ---->|观点对比| R4[4. Retriever<br>按 Company + Agenda 分组召回]
    R4 ---> MS4[5. Map Summarizer<br>分公司文稿独立摘要]
    MS4 ---> GA4[6. Group Aggregator<br>提取共同点/差异点/技术分歧]
    GA4 ---> RW4[7. Report Writer<br>生成公司观点对比报告]
    RW4 ---> VG4

    %% ==================== 统一校验与出口层 ====================
    subgraph 8. Validation Guard [8. Validation Guard 校验与风控门控]
        VG1[RAG 校验<br>检查引用与充分性]
        VG2[摘要校验<br>检查结构与归因]
        VG3[汇总校验<br>检查结构与召回率]
        VG4[对比校验<br>检查公司归因完整性]
    end

    %% 校验出口逻辑
    VG1 & VG2 & VG3 & VG4 --->|校验通过| Out([任务结束 / 输出结果])
    VG1 & VG2 & VG3 & VG4 -.->|召回不足 / 字段缺失| FB[Fallback / Clarification<br>触发澄清机制]
    FB ---> Out

    %% ==================== 共享状态机模块 (底部) ====================
    subgraph SS [Shared State / Job State - 状态机全局共享变量]
        stateData[● intent &emsp;&emsp;&emsp;&emsp; ● selected_docs &emsp;&emsp; ● final_report<br>● slots &emsp;&emsp;&emsp;&emsp;&nbsp; ● summaries &emsp;&emsp;&emsp;&nbsp; ● citations<br>● retrieved_chunks &nbsp; ● aggregated_result &ensp; ● job_status]
    end

    %% 状态读写连接线 (紫色虚线)
    IR -.->|读写| SS
    SP -.->|写| SS
    R1 & R3 & R4 -.->|写 chunks| SS
    MS2 & MS3 & MS4 -.->|写 summaries| SS
    GA3 & GA4 -.->|写 aggregated| SS
    AW1 & RW2 & RW3 & RW4 -.->|写 report/citations| SS
    VG1 & VG2 & VG3 & VG4 -.->|读取校验| SS

    %% ==================== 应用样式 = "font-size:12px;" ===
    class In,Out inputExit;
    class IR,SP,TD mainControl;
    class R1,R3,R4,DS2,MS2,MS3,MS4,GA3,GA4,AW1,RW2,RW3,RW4 operatorNode;
    class VG1,VG2,VG3,VG4,FB guardNode;
    class SS stateContainer;
```
