```mermaid
graph LR
    %% ==================== 工业级极简配色 ====================
    classDef inputExit fill:#F5F5F5,stroke:#9E9E9E,stroke-width:2px,color:#333;
    classDef mainControl fill:#EFF6FF,stroke:#3B82F6,stroke-width:2px,color:#1E3A8A,font-weight:bold;
    classDef opNode fill:#FFFFFF,stroke:#10B981,stroke-width:1.5px,color:#065F46;
    classDef guardNode fill:#FEF2F2,stroke:#EF4444,stroke-width:2px,color:#991B1B,font-weight:bold;

    %% ==================== 1. 主控阶段 ====================
    subgraph Control_Stage [1. 主控决策层]
        In([用户输入]) ---> IR[1. Intent Router]
        IR ---> SP[2. Slot Parser]
        SP ---> TD{3. Task Dispatcher}
    end

    %% ==================== 2. 工具算子流水线 ====================
    subgraph Pipeline_Stage [2. 状态驱动算子流水线 - 节点复用与并行运行]
        %% RAG 分支
        TD ---->|RAG问答| R1[4. Retriever]
        R1 ---> AW1[7. Answer Writer]

        %% 摘要分支
        TD ---->|单篇摘要| DS2[4. Doc Selector]
        DS2 ---> MS2[5. Map Summarizer]
        MS2 ---> RW2[7. Report Writer]

        %% 汇总分支
        TD ---->|Agenda汇总| R3[4. Retriever]
        R3 ---> MS3[5. Map Summarizer]
        MS3 ---> GA3[6. Group Aggregator]
        GA3 ---> RW3[7. Report Writer]

        %% 对比分支
        TD ---->|观点对比| R4[4. Retriever]
        R4 ---> MS4[5. Map Summarizer]
        MS4 ---> GA4[6. Group Aggregator]
        GA4 ---> RW4[7. Report Writer]
    end

    %% ==================== 3. 校验与路由出口 ====================
    subgraph Guard_Stage [3. 严格校验与确定性风控]
        AW1 ---> VG1[8. Validation Guard]
        RW2 ---> VG2[8. Validation Guard]
        RW3 ---> VG3[8. Validation Guard]
        RW4 ---> VG4[8. Validation Guard]
        
        %% 条件路由
        VG1 & VG2 & VG3 & VG4 --->|OK| Out([任务结束])
        VG1 & VG2 & VG3 & VG4 -.->|Fail| FB[Fallback / 动态澄清]
        FB ---> Out
    end

    %% ==================== 4. 全局共享状态机 ====================
    subgraph SS [Shared State / Job State - 全局上下文中枢]
        direction TB
        SD1[● intent / slots]
        SD2[● retrieved_chunks / selected_docs]
        SD3[● summaries / aggregated_result]
        SD4[● final_report / citations / job_status]
    end

    %% ==================== 状态读写关系（标准节点连线，解决报错） ====================
    TD -.->|1. 初始化状态| SS
    Pipeline_Stage -.->|2. 读写上下文| SS
    Guard_Stage -.->|3. 读取并校验| SS

    %% ==================== 样式注入 ====================
    class In,Out inputExit;
    class IR,SP,TD mainControl;
    class R1,AW1,DS2,MS2,RW2,R3,MS3,GA3,RW3,R4,MS4,GA4,RW4 opNode;
    class VG1,VG2,VG3,VG4,FB guardNode;
    style SS fill:#FAFAF9,stroke:#A855F7,stroke-width:2px,stroke-dasharray: 5 5,color:#6B21A8;
```
